"""Bind a complete command line before dispatching it.

this_file: src/twat/common/_launcher.py
"""

from __future__ import annotations

import csv
import inspect
import os
import re
import sys
import traceback
from collections.abc import Sequence
from contextlib import redirect_stdout, suppress
from difflib import get_close_matches
from functools import partial
from inspect import Parameter
from subprocess import SubprocessError
from types import FunctionType
from typing import Any, Never

from twat.common._cli_values import convert, parameter_type


def _usage_error(message: str) -> Never:
    print("Error:", message, file=sys.stderr)
    raise SystemExit(2)


def _unknown(kind: str, token: str, choices: Sequence[str]) -> Never:
    match = get_close_matches(token, choices, n=1)
    hint = f". Did you mean {match[0]}?" if match else ""
    _usage_error(f"Unknown {kind} {token}{hint}")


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
                _usage_error(f"Use {flag}=true or {flag}=false")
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
        try:
            if params[key].kind == Parameter.VAR_POSITIONAL:
                bound.arguments[key] = tuple(convert(item, hint, repeated=True) for item in raw)
            elif params[key].kind == Parameter.VAR_KEYWORD:
                bound.arguments[key] = {k: convert(v, bool if hint is bool else Any) for k, v in raw.items()}
            else:
                bound.arguments[key] = convert(raw, hint)
        except (ValueError, csv.Error):
            _usage_error(f"Invalid value for --{key.replace('_', '-')}: {raw!r} (expected {hint})")
    return bound, verbose


class _CLIOutput:
    """Distinguish a closed stdout from a broken pipe in command or generator code."""

    def __init__(self) -> None:
        self.stream = sys.stdout

    def __getattr__(self, attr: str) -> Any:
        return getattr(self.stream, attr)

    def write(self, text: str) -> int:
        try:
            return self.stream.write(text)
        except BrokenPipeError:
            self._closed()

    def flush(self) -> None:
        try:
            self.stream.flush()
        except BrokenPipeError:
            self._closed()

    def _closed(self) -> Never:
        # Prevent a second failed flush at interpreter shutdown.
        with suppress(BrokenPipeError):
            self.stream.close()
        raise SystemExit(0) from None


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
    """Validate all arguments before calling a function, nested command or public method."""
    from fire import core, helptext, trace  # type: ignore[import-untyped]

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
    with redirect_stdout(_CLIOutput()):
        try:
            if help_requested:
                help_text = helptext.HelpText(commands, trace=trace.FireTrace(commands, name=name))
                # Remove Fire's first-letter aliases only in generated flag entries.
                intro, heading, flags = help_text.partition("\nFLAGS\n")
                print(intro + heading + re.sub(r"(?m)^    -\w, (--\w\w)", r"    \1", flags))
            else:
                bound, verbose = _bind(commands, args, literal)
                result = _invoke(commands, owner, bound)
                core._PrintResult(trace.FireTrace(result, name=name))
            sys.stdout.flush()
        except (Exception, KeyboardInterrupt) as exc:
            if not verbose and not isinstance(
                exc, (ImportError, OSError, ValueError, RuntimeError, SubprocessError, KeyboardInterrupt)
            ):
                raise
            if isinstance(exc, BrokenPipeError):
                # Discard pending progress output without masking the original failure.
                with suppress(SystemExit):
                    sys.stdout.flush()
            if verbose or os.environ.get("TWAT_DEBUG") == "1":
                traceback.print_exc()
            elif not isinstance(exc, KeyboardInterrupt):
                print("Error:", " ".join(str(exc).splitlines()) or type(exc).__name__, file=sys.stderr)
            raise SystemExit(130 if isinstance(exc, KeyboardInterrupt) else 1) from exc
