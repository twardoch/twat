# this_file: src/twat/common/_cli_values.py
"""Resolve annotations and convert CLI arguments."""

from __future__ import annotations

import csv
import inspect
import json
import math
import re
from collections.abc import Iterable, Sequence
from contextlib import suppress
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
    """Resolve parameters without evaluating return types."""
    if param.annotation is Parameter.empty:
        if param.kind == Parameter.VAR_KEYWORD:
            return Any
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


def _fire_value(text: str, repeated: bool) -> Any:
    from fire.parser import DefaultParseValue  # type: ignore[import-untyped]

    if text.lstrip().startswith(("{", "[")):
        with suppress(ValueError):
            return json.loads(text)
    if not repeated or "," not in text:
        with suppress(Exception):
            return DefaultParseValue(text)
    return text


def _union(text: str, hint: Any, repeated: bool) -> Any:
    members = [arg for arg in get_args(hint) if arg is not type(None)]
    if str in members or Path in members:
        groups = [m for m in members if (get_origin(m) or m) in _COLLECTIONS]
        scalars = [str] if str in members else [m for m in members if m not in groups]
        selected = [m for m in groups if _wrapped(text, get_origin(m) or m)]
        members = scalars if repeated else selected or scalars
    for member in members:
        with suppress(ValueError, csv.Error):
            return convert(text, member, repeated=repeated)
    raise ValueError


def _wrapped(text: str, kind: Any) -> bool:
    pair = text[:1] + text[-1:]
    return pair == "[]" or (kind is tuple and pair == "()")


def _items(text: str, kind: Any) -> list[str]:
    if text.endswith("\r\n"):
        text = text[:-2]
    elif text.endswith(("\r", "\n")):
        text = text[:-1]
    if _wrapped(text, kind):
        text = text[1:-1]
    quote = "'" if text.startswith("'") else '"'
    other = '"' if quote == "'" else "'"
    field = rf"{quote}(?:[^{quote}]|{quote}{quote})*{quote}"
    quoted = re.fullmatch(rf"{field}(, *{field})*", text) is not None
    # Even strict CSV accepts stray quotes in unquoted fields. A field that opens with
    # the other quote would be split at its commas, but O'Brien is only text.
    mixed = rf"(?:{field}|(?! *{other})[^{quote},\r\n]*)"
    if not quoted and not re.fullmatch(rf"{mixed}(,{mixed})*", text):
        raise ValueError
    return next(csv.reader([text], quotechar=quote, skipinitialspace=quoted, strict=True))


def _collection(text: str, hint: Any, repeated: bool) -> Any:
    def parse(item: str, arg: Any) -> Any:
        types = get_args(arg) if get_origin(arg) in _UNIONS else (arg,)
        return convert(item.strip() if all(t in (int, float, bool, type(None)) for t in types) else item, arg)

    kind = get_origin(hint) or hint
    items = [text] if repeated else _items(text, kind)
    args = get_args(hint)
    if kind is tuple and (hint == tuple[()] or (args and args[-1] is not ...)):
        return tuple(parse(item, arg) for item, arg in zip(items, args, strict=True))
    item_type = args[0] if args else str
    if item_type is Path and "" in items:
        raise ValueError
    factory = list if kind in (Sequence, Iterable) else kind
    try:
        return factory(parse(item, item_type) for item in items)
    except TypeError as exc:
        # set[Any] may receive unhashable items.
        raise ValueError from exc


def convert(text: str, hint: Any, *, repeated: bool = False) -> Any:
    origin = get_origin(hint)
    if hint in (str, object):
        return text
    if hint is Path:
        return Path(text)
    if hint in (bool, Any) and text.lower() in ("true", "false"):
        return text.lower() == "true"
    if hint is Any:
        return _fire_value(text, repeated)
    if hint is dict or origin is dict:

        def reject_constant(token: str) -> None:
            raise ValueError(token)

        value = json.loads(text, parse_constant=reject_constant)
        if not isinstance(value, dict):
            raise ValueError
        return value
    if hint in (int, float):
        if "_" in text or text.strip() != text:
            raise ValueError
        number = hint(text)
        if hint is float and not math.isfinite(number):
            raise ValueError
        return number
    if origin in _UNIONS:
        return _union(text, hint, repeated)
    if (origin or hint) in _COLLECTIONS:
        return _collection(text, hint, repeated)
    if origin is Literal or (inspect.isclass(hint) and issubclass(hint, Enum)):
        values = get_args(hint) if origin is Literal else list(hint)
        for value in values:
            if text == str(value.value if isinstance(value, Enum) else value):
                return value
    raise ValueError
