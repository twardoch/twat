# this_file: src/twat/common/_cli_values.py
"""Resolve command parameters and convert CLI text without guessing unsupported types."""

from __future__ import annotations

import csv
import inspect
import json
import math
import re
from collections.abc import Iterable, Sequence
from enum import Enum
from inspect import Parameter
from pathlib import Path
from types import SimpleNamespace, UnionType
from typing import Any, Literal, Union, get_args, get_origin, get_type_hints

_COLLECTIONS = (list, tuple, set, frozenset, Sequence, Iterable)
_UNIONS = (Union, UnionType)


def _supported(hint: Any) -> bool:
    origin = get_origin(hint)
    args = get_args(hint)
    if origin is Literal:
        return bool(args)
    if origin in _UNIONS:
        return all(_supported(arg) for arg in args if arg is not type(None))
    kind = origin or hint
    if kind is tuple:
        if len(args) == 2 and args[1] is ...:
            return _supported(args[0])
        return all(_supported(arg) for arg in args)
    if kind is dict:
        return not args or (len(args) == 2 and all(_supported(arg) for arg in args))
    if kind in _COLLECTIONS:
        if not args:
            return True
        if kind in (set, frozenset) and (get_origin(args[0]) or args[0]) in (list, dict, set, Sequence, Iterable):
            return False
        return len(args) == 1 and _supported(args[0])
    return hint in (Any, str, object, bool, int, float, Path) or (inspect.isclass(hint) and issubclass(hint, Enum))


def parameter_type(param: Parameter, namespace: dict[str, Any]) -> Any:
    """Resolve even omitted parameters, without evaluating the return annotation."""
    if param.annotation is Parameter.empty:
        return type(param.default) if type(param.default) in (bool, int, float) else str
    source = SimpleNamespace(__annotations__={param.name: param.annotation})
    try:
        hint = get_type_hints(source, namespace, include_extras=True)[param.name]
    except (NameError, AttributeError, TypeError, SyntaxError) as exc:
        message = f"Cannot resolve annotation for parameter {param.name}: {exc}"
        raise ValueError(message) from exc
    if not _supported(hint):
        message = f"Unsupported annotation for parameter {param.name}: {hint}"
        raise ValueError(message)
    if get_origin(hint) in _UNIONS:
        members = [arg for arg in get_args(hint) if arg is not type(None)]
        if len(members) == 1:
            return members[0]
    return hint


def _fire_value(text: str, *, repeated: bool = False) -> Any:
    from fire.parser import DefaultParseValue  # type: ignore[import-untyped]

    if text.lower() in ("true", "false"):
        return text.lower() == "true"
    if text.lstrip().startswith(("{", "[")):
        try:
            return json.loads(text)
        except ValueError:
            pass
    if repeated and "," in text:
        return text
    try:
        return DefaultParseValue(text)
    except Exception:
        return text


def _union(text: str, hint: Any, *, repeated: bool) -> Any:
    members = [arg for arg in get_args(hint) if arg is not type(None)]
    if str in members or Path in members:
        # A scalar path may itself contain commas. Require brackets to select a collection.
        collections = [m for m in members if (get_origin(m) or m) in _COLLECTIONS]
        scalars = [m for m in members if m not in collections]
        if str in members:
            scalars = [m for m in scalars if m not in (str, Path)] + [str]
        if not _wrapped(text, "[]"):
            collections = [m for m in collections if (get_origin(m) or m) is tuple and _wrapped(text, "()")]
        members = scalars if repeated or not collections else collections
    for member in members:
        try:
            return convert(text, member, repeated=repeated)
        except (ValueError, csv.Error):
            continue
    raise ValueError


def _wrapped(text: str, pair: str) -> bool:
    return text.startswith(pair[0]) and text.endswith(pair[1])


def _items(text: str, kind: Any) -> list[str]:
    if _wrapped(text, "[]") or (kind is tuple and _wrapped(text, "()")):
        text = text[1:-1]
    quote = "'" if text.startswith("'") else '"'
    # Only skip separator spaces in fully quoted lists such as ['a', 'b,c'].
    field = rf"{quote}(?:[^{quote}]|{quote}{quote})*{quote}"
    quoted = text.startswith(quote) and re.fullmatch(rf"{field}(, *{field})*", text) is not None
    return next(csv.reader([text], quotechar=quote, skipinitialspace=quoted, strict=True))


def _collection(text: str, hint: Any, *, repeated: bool) -> Any:
    kind = get_origin(hint) or hint
    items = [text] if repeated else _items(text, kind)
    args = get_args(hint)
    if kind is tuple and (hint == tuple[()] or (args and args[-1] is not ...)):
        return tuple(convert(item, arg) for item, arg in zip(items, args, strict=True))
    item_type = args[0] if args else str
    if item_type is Path and "" in items:
        raise ValueError
    factory = list if kind in (Sequence, Iterable) else kind
    try:
        return factory(convert(item, item_type) for item in items)
    except TypeError as exc:
        # A dynamically parsed item (e.g. set[Any]) may be unhashable.
        raise ValueError from exc


def convert(text: str, hint: Any, *, repeated: bool = False) -> Any:
    origin = get_origin(hint)
    if hint in (str, object):
        return text
    if hint is Path:
        return Path(text)
    if hint is Any:
        return _fire_value(text, repeated=repeated)
    if hint is dict or origin is dict:
        value = _fire_value(text)
        if not isinstance(value, dict):
            raise ValueError
        return value
    if hint is bool:
        if text.lower() in ("true", "false"):
            return text.lower() == "true"
        raise ValueError
    if hint in (int, float):
        if "_" in text or text.strip() != text:
            raise ValueError
        number = hint(text)
        if hint is float and not math.isfinite(number):
            raise ValueError
        return number
    if origin in _UNIONS:
        return _union(text, hint, repeated=repeated)
    if (origin or hint) in _COLLECTIONS:
        return _collection(text, hint, repeated=repeated)
    if origin is Literal or (inspect.isclass(hint) and issubclass(hint, Enum)):
        values = get_args(hint) if origin is Literal else list(hint)
        for value in values:
            if text == str(value.value if isinstance(value, Enum) else value):
                return value
    raise ValueError
