"""Validate and dispatch CLI commands.

this_file: src/twat/common/_launcher.py
"""

from __future__ import annotations

import codecs
import csv
import errno
import inspect
import os
import re
import sys
import traceback
from collections.abc import Sequence
from contextlib import suppress
from difflib import get_close_matches
from functools import partial
from inspect import Parameter
from subprocess import SubprocessError
from types import FunctionType, GeneratorType
from typing import Any, Never, get_origin

from twat import _host
from twat.common._cli_values import convert, parameter_type


def _print_error(message: str) -> None:
    if sys.stderr is not None:  # print() would fall back to stdout.
        print("Error:", message, file=sys.stderr)


def _usage_error(message: str) -> Never:
    _print_error(message)
    raise SystemExit(2)


def _unknown(kind: str, token: str, choices: Sequence[str]) -> Never:
    match = get_close_matches(token, choices, n=1)
    hint = f". Did you mean {match[0]}?" if match else ""
    _usage_error(f"Unknown {kind} {token}{hint}")


def _convert_value(key: str, raw: str, hint: Any, *, repeated: bool = False) -> Any:
    try:
        return convert(raw, hint, repeated=repeated)
    except (ValueError, csv.Error):
        expected = 'JSON object such as {"quality":90}' if (get_origin(hint) or hint) is dict else hint
        _usage_error(f"Invalid value for --{key.replace('_', '-')}: {raw!r} (expected {expected})")


def _bind(fn: Any, args: list[str], literal: list[str]) -> tuple[inspect.BoundArguments, bool]:
    """Bind exact options and convert only supplied values."""
    from fire.core import _IsFlag  # type: ignore[import-untyped]

    # Return types may only be imported under TYPE_CHECKING.
    if sys.version_info >= (3, 14):
        from annotationlib import Format

        sig = inspect.signature(fn, annotation_format=Format.FORWARDREF)
    else:
        sig = inspect.signature(fn)
    params = sig.parameters
    namespace = getattr(inspect.unwrap(fn), "__globals__", {})
    try:
        types = {k: parameter_type(p, namespace) for k, p in params.items()}
    except ValueError as exc:
        _usage_error(str(exc))
    options = {
        k: types[k] for k, p in params.items() if p.kind in (Parameter.POSITIONAL_OR_KEYWORD, Parameter.KEYWORD_ONLY)
    }
    extras = next((types[k] for k, p in params.items() if p.kind == Parameter.VAR_KEYWORD), None)
    options.setdefault("verbose", bool)
    compact = {key.replace("_", "") for key in options}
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
        elif key not in options and (
            extras is None
            or len(key) <= 1
            or key == "help"
            or key.startswith(("_", "no_"))
            or key.replace("_", "") in compact
        ):
            _unknown("option", flag, ["--" + k.replace("_", "-") for k in options])
        elif options.get(key, extras) is bool:
            if not equals:
                following = args[0].lower() if args else ""
                if following in ("yes", "no", "on", "off", "0", "1"):
                    _usage_error(f"Use {flag}=true or {flag}=false")
                value = args.pop(0) if following in ("true", "false") else "true"
            elif value.lower() not in ("true", "false"):
                _usage_error(f"Invalid boolean {value!r}. Use {flag}=true or {flag}=false")
        elif not equals:
            if args and not _IsFlag(args[0]):
                value = args.pop(0)
            elif key not in options:
                value = "true"
            else:
                _usage_error(f"Missing value for {flag}")
        if key in keywords:
            _usage_error(f"Repeated option --{key.replace('_', '-')}")
        keywords[key] = value

    verbose = keywords.get("verbose", "false").lower() == "true"
    if "verbose" not in params:
        keywords.pop("verbose", None)
    positionals.extend(literal)
    try:
        bound = sig.bind(*positionals, **keywords)
    except TypeError as exc:
        _usage_error(f"{exc}: {positionals[-1]!r}" if "too many positional" in str(exc) else str(exc))

    for key, raw in bound.arguments.items():
        hint = types[key]
        if params[key].kind == Parameter.VAR_POSITIONAL:
            bound.arguments[key] = tuple(_convert_value(key, item, hint, repeated=True) for item in raw)
        elif params[key].kind == Parameter.VAR_KEYWORD:
            bound.arguments[key] = {k: _convert_value(k, v, Any if hint is object else hint) for k, v in raw.items()}
        else:
            bound.arguments[key] = _convert_value(key, raw, hint)
    return bound, verbose


def _use_utf8() -> None:
    """Keep redirected output from failing on characters outside the locale's encoding."""
    if os.environ.get("PYTHONIOENCODING"):
        return
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is None or stream.closed or stream.isatty():
            continue
        if codecs.lookup(stream.encoding).name != "utf-8":
            # Changing only the encoding would reset the error handler.
            with suppress(OSError):  # It flushes first. Printing reports a closed pipe later.
                reconfigure(encoding="utf-8", errors=stream.errors)


def _print_line(text: str) -> None:
    try:
        print(text, flush=True)
    except OSError as exc:
        # Windows reports a closed pipe as EINVAL.
        if isinstance(exc, BrokenPipeError) or (os.name == "nt" and exc.errno == errno.EINVAL):
            raise SystemExit(0) from None
        raise


def _print_result(result: Any) -> None:
    from fire import core, value_types  # type: ignore[import-untyped]

    # Iterating a generator still runs command code. Only the write can fail quietly.
    if result is None:
        return
    if value_types.HasCustomStr(result):
        _print_line(str(result))
    elif isinstance(result, (list, set, GeneratorType)):
        for item in result:
            _print_line(core._OneLineResult(item))
    elif isinstance(result, tuple):
        _print_line(core._OneLineResult(result))
    elif isinstance(result, dict) and value_types.IsSimpleGroup(result):
        _print_line(core._DictAsString(result))
    else:
        _print_line(str(result))


def _invoke(commands: Any, owner: Any, bound: inspect.BoundArguments) -> Any:
    if owner:
        try:
            inspect.signature(owner).bind()
        except TypeError as exc:
            _usage_error(f"Cannot construct {owner.__name__} without arguments: {exc}")
        commands = commands.__func__.__get__(owner())
    result = commands(*bound.args, **bound.kwargs)
    if inspect.iscoroutine(result):
        import asyncio

        return asyncio.run(result)
    return result


def run_cli(commands: Any, *, name: str, argv: Sequence[str] | None = None) -> None:
    """Validate arguments before invoking a command."""
    _use_utf8()
    from fire import helptext, trace

    args = list(sys.argv[1:] if argv is None else argv)
    split = args.index("--") if "--" in args else len(args)
    args, literal = args[:split], args[split + 1 :]
    help_requested = any(arg in ("-h", "-help", "--help") or arg.startswith("--help=") for arg in args)
    owner = None
    while isinstance(commands, partial) or not inspect.isroutine(commands):
        if callable(commands) and not inspect.isclass(commands):
            message = f"Unsupported command {type(commands).__name__}. Use a function or a method."
            raise TypeError(message)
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
            if not args and literal:
                _usage_error("Select a command before --")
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

    verbose = False
    try:
        if help_requested:
            help_text = helptext.HelpText(commands, trace=trace.FireTrace(commands, name=name))
            # Strip aliases only from generated flags.
            intro, heading, flags = help_text.partition("\nFLAGS\n")
            _print_line(intro + heading + re.sub(r"(?m)^    -\w, (--\w\w)", r"    \1", flags))
        else:
            bound, verbose = _bind(commands, args, literal)
            if commands is not _host:
                from loguru import logger

                level = "DEBUG" if verbose or os.environ.get("TWAT_DEBUG") == "1" else "WARNING"
                # Variable values in tracebacks could reveal credentials.
                handler = {"sink": sys.stderr, "level": level, "diagnose": False}
                logger.configure(handlers=[] if sys.stderr is None else [handler])
            _print_result(_invoke(commands, owner, bound))
            if sys.stdout is not None and not sys.stdout.closed:
                sys.stdout.flush()
    except (Exception, KeyboardInterrupt, SystemExit) as exc:
        # A failed shutdown flush would replace the command's status with 120.
        if sys.stdout is not None and not sys.stdout.closed:
            try:
                sys.stdout.flush()
            except OSError:
                with suppress(OSError):
                    sys.stdout.close()
        if isinstance(exc, SystemExit):
            raise
        if not verbose and not isinstance(
            exc, (ImportError, OSError, ValueError, RuntimeError, SubprocessError, KeyboardInterrupt)
        ):
            raise
        if verbose or os.environ.get("TWAT_DEBUG") == "1":
            traceback.print_exc()
        elif not isinstance(exc, KeyboardInterrupt):
            _print_error(" ".join(str(exc).splitlines()) or type(exc).__name__)
        raise SystemExit(130 if isinstance(exc, KeyboardInterrupt) else 1) from exc
