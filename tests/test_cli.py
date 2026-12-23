"""Command lines at the shared launcher boundary.

this_file: tests/test_cli.py
"""

from __future__ import annotations

import errno
import io
import os
import subprocess
import sys
from contextlib import suppress
from dataclasses import dataclass
from enum import Enum
from functools import partial
from pathlib import Path
from typing import Any, Literal

import pytest
from fire import Fire  # type: ignore[import-untyped]

from twat.common.cli import run_cli


Calls = list[tuple[str, bool, bool]]
Commands = dict[str, Any]


@pytest.fixture
def calls() -> Calls:
    return []


@pytest.fixture
def commands(calls: Calls) -> Commands:
    def dedup(folder: str, *, apply: bool = False, dry_run: bool = False) -> None:
        """Remove duplicate files."""
        calls.append((folder, apply, dry_run))

    return {"dedup": dedup}


@pytest.mark.parametrize("text", ["2024_01", "1e3", "1,2", "False", "None", "{x:1}", ""])
def test_literal_text(commands: Commands, calls: Calls, text: str) -> None:
    run_cli(commands, name="images", argv=["dedup", text])
    assert calls == [(text, False, False)]


@pytest.mark.parametrize("args", [["--apply", "--help"], ["--apply", "-h"], ["--help", "--bad"]])
def test_help_never_calls(
    commands: Commands, calls: Calls, capsys: pytest.CaptureFixture[str], args: list[str]
) -> None:
    run_cli(commands, name="images", argv=["dedup", "x", *args])
    assert not calls
    output = capsys.readouterr().out
    assert "Remove duplicate files" in output and "--apply" in output
    assert "-a, --apply" not in output


@pytest.mark.parametrize(
    ("args", "message"),
    [
        (["x", "--dryrun"], "--dry-run"),
        (["x", "--apply", "--oops"], "--oops"),
        (["x", "--apply", "maybe"], "maybe"),
        (["x", "--apply=0"], "--apply"),
        (["x", "--apply="], "--apply"),
        (["x", "--apply", "--noapply"], "--apply"),
        (["x", "--dry-run", "--dry_run"], "dry"),
        (["x", "-a"], "-a"),
        (["x", "--a"], "--a"),
        (["x", "extra", "--apply"], "extra"),
        (["x", "--folder=y"], "folder"),
        (["--folder"], "folder"),
        (["--apply"], "folder"),
    ],
)
def test_invalid_command_never_calls(
    commands: Commands, calls: Calls, capsys: pytest.CaptureFixture[str], args: list[str], message: str
) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(commands, name="images", argv=["dedup", *args])
    assert not calls
    assert exc.value.code == 2
    err = capsys.readouterr().err
    assert message in err and len(err.splitlines()) == 1
    if "--dryrun" in args:
        assert "--dryrun" in err


@pytest.mark.parametrize(
    ("args", "expected"),
    [
        (["--apply=false"], False),
        (["--apply", "FaLsE"], False),
        (["--noapply"], False),
        (["--apply"], True),
        (["--apply=TRUE"], True),
        (["--apply", "true"], True),
    ],
)
def test_boolean_options(commands: Commands, calls: Calls, args: list[str], expected: bool) -> None:
    run_cli(commands, name="images", argv=["dedup", "x", "--dry-run", *args])
    assert calls == [("x", expected, True)]


class Format(Enum):
    PNG = "png"
    JPEG = "jpg"


def test_types_and_nested_commands() -> None:
    calls = []

    def convert(
        path: Path,
        prompt: str | int,
        dest: Path | None,
        *sizes: int,
        scale: float | None,
        fmt: Format,
        level: Literal[1, 2],
        mode: Literal["a", "b"],
        q: bool,
    ) -> None:
        calls.append((path, prompt, dest, sizes, scale, fmt, level, mode, q))

    run_cli(
        {"image": {"to_png": convert}},
        name="app",
        argv=[
            "image",
            "to-png",
            "2024_01",
            "1e3",
            "1,2",
            "-3",
            "2",
            "--scale=-1.5e2",
            "--fmt=png",
            "--level=2",
            "--mode=b",
            "-q",
        ],
    )
    assert calls == [(Path("2024_01"), "1e3", Path("1,2"), (-3, 2), -150.0, Format.PNG, 2, "b", True)]


@pytest.mark.parametrize(
    ("option", "value"),
    [
        ("count", "1.5"),
        ("count", "1e3"),
        ("scale", "x"),
        ("scale", "inf"),
        ("mode", "other"),
        ("fmt", "gif"),
        ("sizes", "[2,bad]"),
        ("enabled", "yes"),
    ],
)
def test_invalid_value_never_calls(option: str, value: str, capsys: pytest.CaptureFixture[str]) -> None:
    def command(  # type: ignore[no-untyped-def]  # Test unannotated defaults.
        *,
        count=1,
        scale=1.0,
        mode: Literal["a"] = "a",
        fmt: Format = Format.PNG,
        sizes: list[int] | None = None,
        enabled=False,
    ) -> None:
        pytest.fail("invalid options reached the command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=[f"--{option}", value])
    assert exc.value.code == 2 and option in capsys.readouterr().err


def test_collections_defaults_and_fire_values() -> None:
    calls = []

    def command(  # type: ignore[no-untyped-def]  # Test unannotated defaults.
        text,
        names: list[str],
        sizes: tuple[int, ...],
        data: dict[str, int],
        opaque: Any,
        *,
        enabled=False,
        count=1,
        scale=0.5,
        **kwargs,
    ) -> None:
        calls.append((text, names, sizes, data, opaque, enabled, count, scale, kwargs))

    run_cli(
        command,
        name="app",
        argv=[
            "2024_01",
            '[2024_01,1e3,"1,2"]',
            "1,2",
            '{"a":3}',
            "1,2",
            "--enabled=false",
            "--count=2",
            "--scale",
            "2.5",
            "--backend-opt=[1,2]",
            "--extra",
            "True",
            "--bare",
        ],
    )
    assert calls == [
        (
            "2024_01",
            ["2024_01", "1e3", "1,2"],
            (1, 2),
            {"a": 3},
            (1, 2),
            False,
            2,
            2.5,
            {"backend_opt": [1, 2], "extra": True, "bare": True},
        )
    ]


def test_fire_parse_failures_keep_untyped_literals(capsys: pytest.CaptureFixture[str]) -> None:
    calls = []

    def command(opaque: Any, **kwargs: Any) -> None:
        calls.append((opaque, kwargs))

    run_cli(command, name="app", argv=["{{}}", "--extra={[]}"])
    assert calls == [("{{}}", {"extra": "{[]}"})]
    assert not capsys.readouterr().err


@pytest.mark.parametrize("value", ["{{}}", "{[]}"])
def test_fire_parse_failures_reject_dict(value: str, capsys: pytest.CaptureFixture[str]) -> None:
    def command(data: dict[str, Any]) -> None:
        pytest.fail("invalid dictionary reached the command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=[value])
    assert exc.value.code == 2
    assert len(capsys.readouterr().err.splitlines()) == 1


def test_collection_annotation_variants() -> None:
    calls = []

    def command(bare_list: list, bare_tuple: tuple, optional: list[str] | None, mixed: str | list[str]) -> None:
        calls.append((bare_list, bare_tuple, optional, mixed))

    run_cli(command, name="app", argv=["a,b", "c,d", "[e,f]", "g,h"])
    run_cli(command, name="app", argv=["[a,b]", "(c,d)", "e,f", "[g,h]"])
    assert calls == [
        (["a", "b"], ("c", "d"), ["e", "f"], "g,h"),
        (["a", "b"], ("c", "d"), ["e", "f"], ["g", "h"]),
    ]


def test_path_annotation_variants() -> None:
    calls = []

    def command(
        path: Path,
        optional: Path | None,
        paths: list[Path],
        mixed: str | Path,
        *rest: Path,
    ) -> None:
        calls.append((path, optional, paths, mixed, rest))

    run_cli(command, name="app", argv=["one", "two", "[three,four]", "five", "six", "seven"])
    assert calls == [
        (
            Path("one"),
            Path("two"),
            [Path("three"), Path("four")],
            "five",
            (Path("six"), Path("seven")),
        )
    ]


def test_literal_separator_and_default_argv(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = []

    def forward(tool: str, *args: str) -> None:
        calls.append((tool, args))

    monkeypatch.setattr(sys, "argv", ["audio", "fx", "tool", "--", "--help", "-h", "--", "--dryrun", "1,2"])
    run_cli({"fx": forward}, name="audio")
    assert calls == [("tool", ("--help", "-h", "--", "--dryrun", "1,2"))]


def test_class_and_instance_methods(capsys: pytest.CaptureFixture[str]) -> None:
    events: list[object] = []

    class Search:
        def __init__(self) -> None:
            events.append("init")

        async def web_search(self, query: str, *, top: int = 1) -> list[str]:
            events.append((query, top))
            return ["one", "two"]

        def _private(self) -> None:
            pytest.fail("private method invoked")

        @property
        def hidden(self) -> None:
            pytest.fail("property accessed")

    for args in [["web-search", "x", "--oops"], ["_private"], ["hidden"], ["web-serch"]]:
        with pytest.raises(SystemExit) as exc:
            run_cli(Search, name="search", argv=args)
        assert exc.value.code == 2
    assert "web-search" in capsys.readouterr().err
    run_cli(Search, name="search", argv=["web-search", "--help"])
    assert not events
    capsys.readouterr()
    for target in [Search, Search()]:
        run_cli(target, name="search", argv=["web-search", "1,2", "--top=3"])
        assert capsys.readouterr().out == "one\ntwo\n"
    assert events == ["init", "init", ("1,2", 3), ("1,2", 3)]


@pytest.mark.parametrize("result", [None, "hello", {"a": 2, "longer": "text"}, [1, "two"], (1, 2)])
def test_fire_output(result: Any, capsys: pytest.CaptureFixture[str]) -> None:
    def command() -> Any:
        return result

    Fire(command, command=[], name="app")
    expected = capsys.readouterr().out
    run_cli(command, argv=[], name="app")
    assert capsys.readouterr().out == expected


@pytest.mark.parametrize("nested", [False, True])
def test_result_never_prints_help(nested: bool, capsys: pytest.CaptureFixture[str]) -> None:
    @dataclass
    class CommandResult:
        status: int

    result = CommandResult(7)
    value = {"audio": result} if nested else result
    run_cli(lambda: value, argv=[], name="app")
    assert capsys.readouterr().out == f"{value}\n"


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (FileExistsError("exists"), 1),
        (FileNotFoundError("missing"), 1),
        (OSError(5, "I/O error"), 1),
        (ImportError("install the 'audio' extra"), 1),
        (ValueError("bad\nvalue"), 1),
        (RuntimeError("broken"), 1),
        (subprocess.CalledProcessError(3, "child"), 1),
        (subprocess.TimeoutExpired("child", 5), 1),
        (KeyboardInterrupt(), 130),
        (SystemExit(42), 42),
    ],
)
def test_command_errors(
    error: BaseException, code: int, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TWAT_DEBUG", raising=False)

    def command() -> None:
        raise error

    with pytest.raises(SystemExit) as exc:
        run_cli(command, argv=[], name="app")
    assert exc.value.code == code
    err = capsys.readouterr().err
    if code == 1:
        assert str(error).splitlines()[0] in err and len(err.splitlines()) == 1
    if code == 42:
        assert exc.value is error


def test_command_broken_pipe_is_an_error(capsys: pytest.CaptureFixture[str]) -> None:
    def command() -> None:
        raise BrokenPipeError

    with pytest.raises(SystemExit) as exc:
        run_cli(command, argv=[], name="app")
    assert exc.value.code == 1
    assert capsys.readouterr().err == "Error: BrokenPipeError\n"


@pytest.mark.parametrize(
    ("failure", "code"), [(errno.EPIPE, 0), (errno.EINVAL, 0 if os.name == "nt" else 1), (errno.ENOSPC, 1)]
)
def test_stdout_failure_without_descriptor(failure: int, code: int, monkeypatch: pytest.MonkeyPatch) -> None:
    class Output(io.StringIO):
        def flush(self) -> None:
            raise OSError(failure, os.strerror(failure))

    with monkeypatch.context() as patch, pytest.raises(SystemExit) as exc:
        patch.setattr(sys, "stdout", Output())
        run_cli(lambda: "done", argv=[], name="app")
    assert exc.value.code == code


@pytest.mark.parametrize("argv", [[], ["--help"]])
def test_launcher_write_without_descriptor(argv: list[str], monkeypatch: pytest.MonkeyPatch) -> None:
    class Output(io.StringIO):
        def write(self, text: str) -> int:
            raise BrokenPipeError(errno.EPIPE, "closed")

    with monkeypatch.context() as patch, pytest.raises(SystemExit) as exc:
        patch.setattr(sys, "stdout", Output())
        run_cli(lambda: "done", argv=argv, name="app")
    assert exc.value.code == 0


@pytest.mark.parametrize("unbuffered", [False, True])
@pytest.mark.parametrize("argv", [[], ["--help"]])
def test_closed_stdout_pipe_exits_cleanly(argv: list[str], unbuffered: bool) -> None:
    result = _closed_pipe("return 'result'", argv, unbuffered)
    assert result.stderr == ""
    assert result.returncode == 0


@pytest.mark.parametrize("unbuffered", [False, True])
@pytest.mark.parametrize(
    "body",
    [
        "print('progress')",
        "print('progress'); return []",
        "print('progress', flush=True)",
        "sys.stdout.buffer.write(b'x' * 1000000)",
        "sys.stdout.writelines(['x' * 1000000])",
        "with sys.stdout: print('progress')",
        "reader, writer = os.pipe(); os.close(reader); os.write(writer, b'upload')",
        "reader, writer = os.pipe(); os.close(reader); yield os.write(writer, b'upload')",
    ],
)
def test_command_pipe_failure_with_closed_stdout(body: str, unbuffered: bool) -> None:
    result = _closed_pipe(body, [], unbuffered)
    assert result.returncode == 1
    code = errno.EINVAL if os.name == "nt" else errno.EPIPE
    assert result.stderr == f"Error: [Errno {code}] {os.strerror(code)}\n"


# On Windows, Fire loads colorama, whose sys.stdout wrapper flushes every write.
_PENDING = "print('progress', file=sys.__stdout__)"


@pytest.mark.parametrize("error", [BrokenPipeError("child"), BrokenPipeError(errno.EPIPE, "child")])
def test_command_error_wins_over_pending_stdout(error: BrokenPipeError) -> None:
    result = _closed_pipe(f"{_PENDING}; raise {error!r}", [], False)
    assert result.returncode == 1
    assert result.stderr == f"Error: {error}\n"


def test_value_error_wins_over_pending_stdout() -> None:
    result = _closed_pipe(f"{_PENDING}; raise ValueError('bad input')", [], False)
    assert result.returncode == 1
    assert result.stderr == "Error: bad input\n"


def _closed_pipe(body: str, argv: list[str], unbuffered: bool) -> subprocess.CompletedProcess[str]:
    script = f"""import errno, os, sys
from twat.common.cli import run_cli
def command():
    {body}
run_cli(command, name='app', argv={argv!r})
"""
    reader, writer = os.pipe()
    os.close(reader)
    args = [sys.executable, "-u"] if unbuffered else [sys.executable]
    with os.fdopen(writer, "wb") as pipe:
        return subprocess.run([*args, "-c", script], stdout=pipe, stderr=subprocess.PIPE, text=True, check=False)


@pytest.mark.parametrize("explicit", [False, True])
@pytest.mark.parametrize("argv", [[], ["--help"], ["--fail"]])
def test_redirected_output_is_utf8(argv: list[str], explicit: bool, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    if explicit:
        monkeypatch.setenv("PYTHONIOENCODING", "cp1252:replace")

    def command(*, fail: bool = False) -> str:
        """Turn a \u2192 b."""
        if fail:
            msg = "\u017c\u00f3\u0142\u0107"
            raise ValueError(msg)
        return "\u017c\u00f3\u0142\u0107"

    out, err = io.BytesIO(), io.BytesIO()
    stdout = io.TextIOWrapper(out, encoding="cp1252", errors="replace" if explicit else "strict")
    stderr = io.TextIOWrapper(err, encoding="cp1252", errors="backslashreplace")
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stdout)
        patch.setattr(sys, "stderr", stderr)
        with suppress(SystemExit):
            run_cli(command, argv=argv, name="app")
        stdout.flush()
        stderr.flush()
    assert stderr.errors == "backslashreplace"
    assert stdout.encoding == stderr.encoding == ("cp1252" if explicit else "utf-8")
    text = (err if argv == ["--fail"] else out).getvalue().decode(stdout.encoding)
    expected = "\u2192" if argv == ["--help"] else "\u017c\u00f3\u0142\u0107"
    assert (expected in text) != explicit


@pytest.mark.parametrize("kind", ["none", "closed", "plain"])
def test_unusual_streams_are_left_alone(kind: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    calls: list[str] = []
    stream = {"none": None, "closed": io.TextIOWrapper(io.BytesIO(), encoding="cp1252"), "plain": io.StringIO()}[kind]
    if kind == "closed" and stream is not None:
        stream.close()
    with monkeypatch.context() as patch:
        patch.setattr(sys, "stdout", stream)
        patch.setattr(sys, "stderr", stream)
        run_cli(lambda: calls.append("ran"), argv=[], name="app")
    assert calls == ["ran"]


@pytest.mark.parametrize("args", [[], ["--verbose"]])
def test_debug_traceback(args: list[str], capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("TWAT_DEBUG", "0" if args else "1")

    def command() -> None:
        msg = "fail"
        raise RuntimeError(msg)

    with pytest.raises(SystemExit) as exc:
        run_cli(command, argv=args, name="app")
    assert exc.value.code == 1
    assert "Traceback" in capsys.readouterr().err


def test_import_is_light() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, twat.common.cli; assert not {'rich','loguru','pydantic'} & sys.modules.keys()",
        ],
        check=True,
    )


def test_flags_before_folder(commands: Commands, calls: Calls) -> None:
    run_cli(commands, name="images", argv=["dedup", "--verbose", "--dry-run", "2024_01"])
    assert calls == [("2024_01", False, True)]


@pytest.mark.parametrize("args", [["--=bad"], ["--a"], ["-a"], ["--new-key=1", "--new_key=2"]])
def test_kwargs_reject_invalid_options(args: list[str]) -> None:
    def command(*, apply: bool = False, **kwargs: Any) -> None:
        pytest.fail("invalid options reached the command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=["--apply", *args])
    assert exc.value.code == 2


def test_list_literals() -> None:
    calls = []

    def command(paths: list[str]) -> None:
        calls.append(paths)

    run_cli(command, name="app", argv=["['2024_01', '1e3', '1,2']"])
    run_cli(command, name="app", argv=["[a,b)"])
    assert calls == [["2024_01", "1e3", "1,2"], ["[a", "b)"]]


def test_declared_verbose_and_optional_bool(
    capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TWAT_DEBUG", raising=False)
    calls = []

    def command(verbose: bool | None = None) -> None:
        calls.append(verbose)
        msg = "fail"
        raise RuntimeError(msg)

    for flag, expected in [("--verbose=false", False), ("--verbose", True)]:
        with pytest.raises(SystemExit) as exc:
            run_cli(command, name="app", argv=[flag])
        assert exc.value.code == 1
        assert ("Traceback" in capsys.readouterr().err) == expected
    assert calls == [False, True]


def test_cli_process_exit_and_output() -> None:
    script = """
import sys
from twat.common.cli import run_cli

if sys.version_info < (3, 14):
    Output = None  # Older Python evaluates the return annotation immediately.

def command(folder: str, *, apply: bool = False) -> Output:
    print(repr((folder, apply)))

run_cli(command, name="images")
"""
    for args, status, output in [
        (["2024_01", "--apply=false"], 0, "('2024_01', False)"),
        (["1e3", "--apply", "--dryrun"], 2, ""),
        (["1,2", "--apply", "extra"], 2, ""),
    ]:
        result = subprocess.run([sys.executable, "-c", script, *args], capture_output=True, text=True, check=False)
        assert result.returncode == status
        assert result.stdout.strip() == output


def test_return_type_need_not_be_imported(capsys: pytest.CaptureFixture[str]) -> None:
    def command(count: int) -> str:
        return str(count + 1)

    command.__annotations__["return"] = "OnlyImportedForTypeChecking"
    run_cli(command, argv=["2"], name="app")
    assert capsys.readouterr().out == "3\n"


@pytest.mark.parametrize("following", ["yes", "NO", "On", "off", "0", "1", "=no"])
def test_ambiguous_switch_never_calls(following: str, capsys: pytest.CaptureFixture[str]) -> None:
    def concat(output: str, *inputs: str, overwrite: bool = False) -> None:
        pytest.fail("ambiguous overwrite reached command")

    args = ["--overwrite=no"] if following == "=no" else ["--overwrite", following]
    with pytest.raises(SystemExit) as exc:
        run_cli(concat, name="app", argv=[*args, "out", "a"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "--overwrite=true" in err and "--overwrite=false" in err


def test_switch_among_variadic_inputs() -> None:
    calls = []

    def optimize(*inputs: str, overwrite: bool = False) -> None:
        calls.append((inputs, overwrite))

    for args in [["--overwrite", "a", "b"], ["a", "--overwrite", "b"], ["a", "b", "--overwrite"]]:
        run_cli(optimize, name="app", argv=args)
    assert calls == [(("a", "b"), True)] * 3


@pytest.mark.parametrize("flag", ["-h", "-help", "--help", "--help=false"])
def test_help_with_extras_preserves_docstrings(flag: str, capsys: pytest.CaptureFixture[str]) -> None:
    def command(*, yes: bool = False, **kwargs: Any) -> None:
        """Show help.

        -x, --yes in a description
        """
        pytest.fail("help reached command")

    run_cli(command, name="app", argv=[flag])
    help_text = capsys.readouterr().out
    assert "-x, --yes in a description" in help_text and "-y, --yes" not in help_text


@pytest.mark.parametrize("flag", ["--no-dry-run", "--no-missing", "---dry-run", "--dryrun", "--verbose=junk"])
def test_unsafe_extras_never_call(flag: str) -> None:
    def command(*, dry_run: bool = False, **kwargs: Any) -> None:
        pytest.fail("unsafe option reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=[flag])
    assert exc.value.code == 2


def test_verbose_is_reserved_with_extras() -> None:
    def command(**kwargs: Any) -> None:
        assert kwargs == {"foo": False}

    run_cli(command, name="app", argv=["--verbose", "--foo=false"])


def test_literal_separator_requires_command(commands: Commands) -> None:
    with pytest.raises(SystemExit) as exc:
        run_cli(commands, name="app", argv=["--", "dedup", "x"])
    assert exc.value.code == 2


def test_unsupported_callables() -> None:
    class Callable:
        def __call__(self) -> None:
            pytest.fail("unsupported callable invoked")

    for target in [Callable(), partial(str, "x")]:
        with pytest.raises(TypeError, match="Unsupported command"):
            run_cli(target, name="app", argv=["x"])


def test_constructor_requires_arguments(capsys: pytest.CaptureFixture[str]) -> None:
    class Group:
        def __init__(self, value: str) -> None:
            self.value = value

        def run(self) -> str:
            return self.value

    run_cli(Group, name="app", argv=["run", "--help"])
    with pytest.raises(SystemExit) as exc:
        run_cli(Group, name="app", argv=["run"])
    assert exc.value.code == 2 and "Group" in capsys.readouterr().err


@pytest.mark.parametrize(
    ("argv", "debug", "show_debug"),
    [([], "0", False), (["--verbose"], "0", True), ([], "1", True), (["--verbose=false"], "0", False)],
)
def test_cli_logging(
    argv: list[str], debug: str, show_debug: bool, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    from loguru import logger

    def command() -> str:
        logger.debug("details")
        logger.info("progress")
        logger.warning("caution")
        logger.configure(handlers=[{"sink": sys.stderr, "format": "plugin {message}"}])
        logger.info("override")
        return "result"

    monkeypatch.setenv("TWAT_DEBUG", debug)
    logger.configure(handlers=[{"sink": sys.stdout}])
    try:
        run_cli(command, name="app", argv=argv)
    finally:
        logger.remove()
    out, err = capsys.readouterr()
    assert out == "result\n"
    assert err.count("caution") == 1
    assert err.count("details") == err.count("progress") == int(show_debug)
    assert err.endswith("plugin override\n")


def test_host_list_does_not_import_loguru(monkeypatch: pytest.MonkeyPatch) -> None:
    import twat

    monkeypatch.setitem(sys.modules, "loguru", None)
    monkeypatch.setattr(sys, "argv", ["twat", "--list"])
    with pytest.raises(SystemExit) as exc:
        twat.main()
    assert exc.value.code == 0


def test_loguru_when_exception_logged_then_no_variable_values(capsys: pytest.CaptureFixture[str]) -> None:
    def command() -> None:
        from loguru import logger

        value = "hidden-value-123"
        try:
            int(value + "x")
        except ValueError:
            logger.opt(exception=True).warning("failed")

    run_cli(command, name="demo", argv=[])
    err = capsys.readouterr().err
    assert "failed" in err and "└ " not in err


@pytest.mark.skipif(os.name == "nt", reason="needs a POSIX shell")
@pytest.mark.parametrize(
    ("body", "code", "error"), [("raise ValueError('bad')", 1, "Error: bad"), ("return 'ok'", 0, "")]
)
def test_stdout_when_closed_from_the_start_then_no_traceback(body: str, code: int, error: str) -> None:
    script = f"from twat.common.cli import run_cli\ndef go():\n    {body}\nrun_cli({{'go': go}}, argv=['go'], name='x')"
    result = subprocess.run(
        ["/bin/sh", "-c", 'exec "$0" -c "$1" >&-', sys.executable, script],
        stderr=subprocess.PIPE,
        text=True,
        check=False,
    )
    assert (result.returncode, result.stderr.strip()) == (code, error)


@pytest.mark.skipif(os.name == "nt", reason="needs a POSIX shell")
@pytest.mark.parametrize(("argv", "code"), [(["go"], 1), (["nope"], 2)])
def test_stderr_when_closed_then_error_stays_out_of_stdout(argv: list[str], code: int) -> None:
    script = (
        "from twat.common.cli import run_cli\ndef go():\n    raise ValueError('bad')\n"
        f"run_cli({{'go': go}}, argv={argv!r}, name='x')"
    )
    result = subprocess.run(
        ["/bin/sh", "-c", 'exec "$0" -c "$1" 2>&-', sys.executable, script], stdout=subprocess.PIPE, check=False
    )
    assert (result.returncode, result.stdout) == (code, b"")


def test_stdout_when_flush_fails_during_reconfigure_then_no_error(monkeypatch: pytest.MonkeyPatch) -> None:
    class Gone(io.TextIOWrapper):
        def reconfigure(self, **kwargs: object) -> None:
            raise BrokenPipeError(errno.EPIPE, "gone")

    monkeypatch.delenv("PYTHONIOENCODING", raising=False)
    monkeypatch.setattr(sys, "stdout", Gone(io.BytesIO(), encoding="cp1252"))
    run_cli({"go": lambda: None}, argv=["go"], name="x")
