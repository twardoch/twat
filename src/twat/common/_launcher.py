"""Bind a complete command line before dispatching it.

this_file: src/twat/common/_launcher.py
"""

from __future__ import annotations

import csv
import inspect
import math
import os
import re
import sys
import traceback
from collections.abc import Sequence
from contextlib import suppress
from difflib import get_close_matches
from enum import Enum
from inspect import Parameter
from pathlib import Path
from types import FunctionType, SimpleNamespace, UnionType
from typing import Any, Literal, Never, Union, get_args, get_origin, get_type_hints


def _usage_error(message: str) -> Never:
    print("Error:", message, file=sys.stderr)
    raise SystemExit(2)


def _unknown(kind: str, token: str, choices: Sequence[str]) -> Never:
    match = get_close_matches(token, choices, n=1)
    hint = f". Did you mean {match[0]}?" if match else ""
    _usage_error(f"Unknown {kind} {token}{hint}")


def _annotation(hint: Any, default: Any = None) -> Any:
    if hint is Parameter.empty:
        return type(default) if type(default) in (bool, int, float) else str
    if get_origin(hint) in (Union, UnionType):
        members = tuple(member for member in get_args(hint) if member is not type(None))
        if len(members) == 1:
            return members[0]
        if str in members and list[str] in members:
            return str | list[str]
        if str in members or Path in members:
            return str
        return members[0]
    return hint


def _fire_value(text: str) -> Any:
    from fire.parser import DefaultParseValue  # type: ignore[import-untyped]

    try:
        return DefaultParseValue(text)
    except Exception:
        return text


def _convert(text: str, hint: Any) -> Any:
    origin = get_origin(hint)
    if hint is Any:
        return _fire_value(text)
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
    if origin is Literal or (inspect.isclass(hint) and issubclass(hint, Enum)):
        values = get_args(hint) if origin is Literal else list(hint)
        for value in values:
            if text == str(value.value if isinstance(value, Enum) else value):
                return value
        raise ValueError
    if hint == str | list[str]:
        return _convert(text, list[str]) if text.startswith("[") and text.endswith("]") else text
    if hint in (list, tuple) or origin in (list, tuple):
        if text.startswith(("[", "(")):
            if not text.endswith("]" if text[0] == "[" else ")"):
                raise ValueError
            text = text[1:-1]
        quote = "'" if text.lstrip().startswith("'") else '"'
        items = next(csv.reader([text], quotechar=quote, skipinitialspace=True, strict=True))
        collection = origin or hint
        args = get_args(hint)
        item_hint = _annotation(args[0]) if args else str
        return collection(_convert(item, item_hint) for item in items)
    if hint is Path:
        return Path(text)
    return text


def _bind(fn: Any, args: list[str], literal: list[str]) -> tuple[inspect.BoundArguments, bool]:
    """Collect options without abbreviations, then bind and convert supplied values only."""
    from fire.core import _IsFlag  # type: ignore[import-untyped]

    # Return types may only be imported under TYPE_CHECKING.
    if sys.version_info >= (3, 14):
        from annotationlib import Format

        sig = inspect.signature(fn, annotation_format=Format.FORWARDREF)
    else:
        sig = inspect.signature(fn)
    params = sig.parameters
    annotations = {k: p.annotation for k, p in params.items() if p.annotation is not Parameter.empty}
    try:
        hints = get_type_hints(
            SimpleNamespace(__annotations__=annotations), getattr(inspect.unwrap(fn), "__globals__", {})
        )
    except NameError as exc:
        _usage_error(f"Cannot resolve command annotations: {exc}")
    types = {k: _annotation(hints.get(k, Parameter.empty), p.default) for k, p in params.items()}
    options = {
        k: types[k] for k, p in params.items() if p.kind in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
    }
    extras = any(p.kind == Parameter.VAR_KEYWORD for p in params.values())
    required = sum(
        p.kind in (Parameter.POSITIONAL_ONLY, Parameter.POSITIONAL_OR_KEYWORD) and p.default is Parameter.empty
        for p in params.values()
    )
    options.setdefault("verbose", bool)
    positionals = []
    keywords = {}
    while args:
        token = args.pop(0)
        if not _IsFlag(token):
            positionals.append(token)
            continue
        flag, equals, value = token.partition("=")
        key = flag.removeprefix("--" if flag.startswith("--") else "-").replace("-", "_")
        if key not in options and key.startswith("no") and options.get(key[2:]) is bool:
            if equals:
                _usage_error(f"Unexpected value for {flag}")
            key, value = key[2:], "false"
        elif key not in options and (not extras or len(key) <= 1):
            _unknown("option", flag, ["--" + k.replace("_", "-") for k in options])
        elif not equals:
            has_value = args and not _IsFlag(args[0])
            if (
                options.get(key) is bool
                and has_value
                and args[0].lower() not in ("true", "false")
                and len(positionals) < required
            ):
                # A bare switch may precede a required positional.
                value = "True"
            elif has_value:
                value = args.pop(0)
            elif options.get(key, bool) is bool:
                value = "True"
            else:
                _usage_error(f"Missing value for {flag}")
        if key in keywords:
            _usage_error(f"Repeated option --{key.replace('_', '-')}")
        keywords[key] = value

    verbose = keywords.get("verbose", "false").lower() == "true"
    if "verbose" not in params and not extras and "verbose" in keywords:
        if keywords.pop("verbose").lower() not in ("true", "false"):
            _usage_error("Invalid value for --verbose")
    positionals.extend(literal)
    try:
        bound = sig.bind(*positionals, **keywords)
    except TypeError as exc:
        _usage_error(f"{exc}: {positionals[-1]!r}" if "too many positional" in str(exc) else str(exc))

    for key, raw in bound.arguments.items():
        hint = types[key]
        try:
            if params[key].kind == Parameter.VAR_POSITIONAL:
                bound.arguments[key] = tuple(_convert(item, hint) for item in raw)
            elif params[key].kind == Parameter.VAR_KEYWORD:
                bound.arguments[key] = {k: _convert(v, Any) for k, v in raw.items()}
            else:
                bound.arguments[key] = _convert(raw, hint)
        except (ValueError, csv.Error):
            _usage_error(f"Invalid value for --{key.replace('_', '-')}: {raw!r} (expected {hint})")
    return bound, verbose


def run_cli(commands: Any, *, name: str, argv: Sequence[str] | None = None) -> None:
    """Validate all arguments before calling a function, nested command or public method."""
    from fire import core, helptext, trace  # type: ignore[import-untyped]

    args = list(sys.argv[1:] if argv is None else argv)
    split = args.index("--") if "--" in args else len(args)
    args, literal = args[:split], args[split + 1 :]
    help_requested = "--help" in args or "-h" in args
    owner = None
    while not inspect.isroutine(commands):
        if not isinstance(commands, dict):
            target = commands
            commands = {
                k: getattr(target, k)
                for k, method in inspect.getmembers_static(target)
                if not k.startswith("_") and isinstance(method, (staticmethod, classmethod, FunctionType))
            }
            if inspect.isclass(target):
                owner = target
        choices = {k.replace("_", "-"): v for k, v in commands.items()}
        if not args or args[0].replace("_", "-") not in choices:
            if help_requested or not args:
                help_requested = True
                break
            _unknown("command", args[0], list(choices))
        verb = args.pop(0).replace("_", "-")
        name += f" {verb}"
        commands = choices[verb]
        if owner and inspect.isfunction(inspect.getattr_static(owner, verb.replace("-", "_"))):
            # Bind self for inspection without constructing the class before validation.
            commands = commands.__get__(owner)
        else:
            owner = None

    if help_requested:
        help_text = helptext.HelpText(commands, trace=trace.FireTrace(commands, name=name))
        # Fire advertises first-letter aliases even when the launcher rejects them.
        print(re.sub(r"(?m)^( +)-\w, (--\w\w)", r"\1\2", help_text))
        return

    bound, verbose = _bind(commands, args, literal)
    try:
        if owner:
            commands = commands.__func__.__get__(owner())
        result = commands(*bound.args, **bound.kwargs)
        if inspect.iscoroutine(result):
            import asyncio

            result = asyncio.run(result)
        core._PrintResult(trace.FireTrace(result, name=name))
        sys.stdout.flush()
    except BrokenPipeError:
        # A buffered write can otherwise fail again at interpreter shutdown.
        try:
            sys.stdout.flush()
        except BrokenPipeError:
            with suppress(BrokenPipeError):
                sys.stdout.close()
        raise SystemExit(0) from None
    except (ImportError, OSError, ValueError, RuntimeError, KeyboardInterrupt) as exc:
        if verbose or os.environ.get("TWAT_DEBUG") == "1":
            traceback.print_exc()
        elif not isinstance(exc, KeyboardInterrupt):
            print("Error:", " ".join(str(exc).splitlines()), file=sys.stderr)
        raise SystemExit(130 if isinstance(exc, KeyboardInterrupt) else 1) from exc
