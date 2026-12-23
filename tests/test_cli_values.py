# this_file: tests/test_cli_values.py
"""Conversions at the public launcher boundary."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from enum import Enum
from pathlib import Path
from typing import Any, Literal

import pytest

from twat.common._cli_values import convert
from twat.common.cli import run_cli


class Mode(Enum):
    COPY = "copy"
    MOVE = "move"


@pytest.mark.parametrize("text", ["007", "00112233", "1e3", "false"])
def test_string_union_preserves_scalar_text(text: str) -> None:
    def command(color: int | float | bool | str | list[int] | None) -> None:
        assert color == text

    run_cli(command, name="app", argv=[f"--color={text}"])


def test_string_union_extras_preserve_text() -> None:
    def command(**values: str | int) -> None:
        assert values == {"color": "123", "label": "false"}

    run_cli(command, name="app", argv=["--color=123", "--label=false"])


def test_object_extras_keep_boolean_conversion() -> None:
    def command(**values: object) -> None:
        assert values["enabled"] is False

    run_cli(command, name="app", argv=["--enabled=false"])


@pytest.mark.parametrize("text", ["{a: false}", '{"a": false,}', "{a: null}", '{"a": NaN}', "[]", "false"])
def test_dict_requires_json_object(text: str, capsys: pytest.CaptureFixture[str]) -> None:
    def command(options: dict[str, Any]) -> None:
        pytest.fail("invalid options reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=[f"--options={text}"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "--options" in err and "JSON" in err and '{"quality":90}' in err


def test_dict_extras_require_json(capsys: pytest.CaptureFixture[str]) -> None:
    def command(**options: dict[str, Any]) -> None:
        pytest.fail("invalid dictionary reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=['--auth={"token":"private"}', "--config={a:false}"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "JSON" in err and "--config" in err and "{a:false}" in err
    assert "private" not in err and "auth" not in err and "--options" not in err


def test_repeated_conversion_error_only_shows_bad_value(capsys: pytest.CaptureFixture[str]) -> None:
    def command(*counts: int) -> None:
        pytest.fail("invalid count reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=["98765", "bad"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "counts" in err and "bad" in err and "int" in err and "98765" not in err


def test_numeric_union_items_allow_spaces() -> None:
    def command(values: list[int | float]) -> None:
        assert values == [1, 2.5]

    run_cli(command, name="app", argv=["[1, 2.5]"])


def test_spaces_trimmed_only_for_numeric_and_boolean_items() -> None:
    def command(box: list[int], point: tuple[float, float], flags: list[bool], pair: tuple[str, int]) -> None:
        assert box == [0, 0, 10, 10] and point == (1.0, 2.0)
        assert flags == [True, False] and pair == (" x ", 2)

    run_cli(command, name="app", argv=["0, 0, 10 , 10", "(1.0, 2.0)", "[ true, false ]", " x , 2"])


@pytest.mark.parametrize(
    "text",
    ['a, "b,c"', 'a"b,c', '["x", y"z]', "'a', \"b,c\"", "a,'b,c'", "a, 'b,c'"],
)
def test_invalid_csv_never_dispatches(text: str) -> None:
    def command(names: list[str]) -> None:
        pytest.fail("malformed CSV reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=[text])
    assert exc.value.code == 2


@pytest.mark.parametrize("line_end", ["\n", "\r", "\r\n"])
def test_csv_accepts_one_trailing_line_end(line_end: str) -> None:
    def command(names: list[str]) -> None:
        assert names == ["a", 'b"c']

    run_cli(command, name="app", argv=[f'a,"b""c"{line_end}'])


@pytest.mark.parametrize("line_ends", ["\n\n", "\r\r", "\r\n\r\n"])
def test_csv_rejects_more_than_one_record(line_ends: str) -> None:
    def command(names: list[str]) -> None:
        pytest.fail("multiple CSV records reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=[f'a,"b,c"{line_ends}'])
    assert exc.value.code == 2


def test_json_and_fire_values() -> None:
    calls = []

    def command(data: dict[str, Any], opaque: Any, **kwargs: Any) -> None:
        calls.append((data, opaque, kwargs))

    run_cli(
        command,
        name="app",
        argv=[
            '{"a":[true,false,null],"b":"false"}',
            "FaLse",
            "--foo=TrUe",
            "--bar=false",
            '--nested={"enabled":false}',
        ],
    )
    assert calls == [
        ({"a": [True, False, None], "b": "false"}, False, {"foo": True, "bar": False, "nested": {"enabled": False}})
    ]


def test_container_types() -> None:
    calls = []

    def command(
        box: Sequence[int] | None,
        weights: Iterable[float],
        names: set[str],
        ids: frozenset[int],
        *,
        area: tuple[int, int, int, int],
        point: tuple[str, int],
    ) -> None:
        calls.append((box, weights, names, ids, area, point))

    run_cli(command, name="app", argv=["0,1,2,3", "1.5,2", "a,b,a", "2,3", "--area=(0,1,2,3)", "--point=x,1"])
    assert calls == [([0, 1, 2, 3], [1.5, 2.0], {"a", "b"}, frozenset({2, 3}), (0, 1, 2, 3), ("x", 1))]
    assert isinstance(calls[0][3], frozenset)


@pytest.mark.parametrize("value", ["1,2,3", "1,2,3,4,5"])
def test_fixed_tuple_length(value: str) -> None:
    def crop(box: tuple[int, int, int, int]) -> None:
        pytest.fail("invalid box reached crop")

    with pytest.raises(SystemExit) as exc:
        run_cli(crop, name="crop", argv=[value])
    assert exc.value.code == 2


def test_union_and_choice_items() -> None:
    calls = []

    def command(
        scale: int | float,
        count: int | Literal["auto"],
        modes: list[Mode],
        levels: list[Literal[1, 2]],
        *,
        photos: str | list[Path],
        languages: str | tuple[str, ...],
        files: Path | list[Path],
    ) -> None:
        calls.append((scale, count, modes, levels, photos, languages, files))

    run_cli(
        command,
        name="app",
        argv=["1.5", "auto", "copy,move", "2,1", "--photos=[a,b]", "--languages=[en,fr]", "--files=[c,d]"],
    )
    run_cli(command, name="app", argv=["1", "3", "copy", "1", "--photos=a,b", "--languages=en,fr", "--files=c,d"])
    assert calls == [
        (1.5, "auto", [Mode.COPY, Mode.MOVE], [2, 1], [Path("a"), Path("b")], ("en", "fr"), [Path("c"), Path("d")]),
        (1, 3, [Mode.COPY], [1], "a,b", "en,fr", Path("c,d")),
    ]


@pytest.mark.parametrize(
    "hint", ["complex", "set[list[int]]", "list[complex]", "str | complex", "os.Nope", "OnlyForTypeChecking"]
)
def test_bad_parameter_annotation_preempts_call_but_not_help(hint: str, capsys: pytest.CaptureFixture[str]) -> None:
    def command(*, setting: Any = None) -> None:
        pytest.fail("unsupported parameter reached command")

    command.__annotations__["setting"] = hint
    run_cli(command, name="app", argv=["--help"])
    assert "--setting" in capsys.readouterr().out
    with pytest.raises(SystemExit) as exc:
        run_cli({"go": command}, name="app", argv=["go"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "setting" in err and "annotation" in err.lower()


def test_literal_items_and_repeated_paths() -> None:
    calls = []

    def command(*paths: Path, names: list[str]) -> None:
        calls.append((paths, names))

    run_cli(command, name="app", argv=["a,b", "(q)", "--names", "[(draft), (1).png,  abc,[[x]]]"])
    run_cli(command, name="app", argv=["--names=(1).png, [a], b "])
    run_cli(command, name="app", argv=["--names=[draft"])
    run_cli(command, name="app", argv=['--names=["x",  y]'])
    assert calls == [
        ((Path("a,b"), Path("(q)")), ["(draft)", " (1).png", "  abc", "[[x]]"]),
        ((), ["(1).png", " [a]", " b "]),
        ((), ["[draft"]),
        ((), ["x", "  y"]),
    ]


def test_empty_path_item_does_not_become_current_directory() -> None:
    def command(paths: list[Path]) -> None:
        pytest.fail("empty path reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=["a,"])
    assert exc.value.code == 2


def test_repeated_values_never_split() -> None:
    def command(*paths: list[str]) -> None:
        assert paths == (["a,b"], ["[x]"])

    run_cli(command, name="app", argv=["a,b", "[x]"])


def test_empty_tuple_requires_zero_items() -> None:
    def command(items: tuple[()]) -> None:
        pytest.fail("nonempty tuple reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=["a"])
    assert exc.value.code == 2


def test_boolean_extras_reject_non_booleans(capsys: pytest.CaptureFixture[str]) -> None:
    def command(**kwargs: bool) -> None:
        pytest.fail("invalid boolean reached command")

    with pytest.raises(SystemExit) as exc:
        run_cli(command, name="app", argv=["--other=true", "--apply=oops"])
    err = capsys.readouterr().err
    assert exc.value.code == 2 and "--apply" in err and "oops" in err and "bool" in err and "other" not in err


def test_any_repeated_names_keep_commas() -> None:
    def command(*paths: Any) -> None:
        assert paths == ("a,b", False)

    run_cli(command, name="app", argv=["a,b", "false"])


def test_typed_boolean_extra_is_a_switch() -> None:
    def command(*paths: str, **kwargs: bool) -> None:
        assert paths == ("input",)
        assert kwargs == {"enabled": True}

    run_cli(command, name="app", argv=["--enabled", "input"])


def test_union_tries_each_bracketed_collection() -> None:
    def command(values: str | list[int] | list[str]) -> None:
        assert values == ["a", "b"]

    run_cli(command, name="app", argv=["[a,b]"])


def test_repeated_string_path_union_keeps_text() -> None:
    def command(*paths: Path | str) -> None:
        assert paths == ("a,b",)

    run_cli(command, name="app", argv=["a,b"])


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("O'Brien.png,b.png", ["O'Brien.png", "b.png"]),
        ('"O\'Brien, Pat","Smith, John"', ["O'Brien, Pat", "Smith, John"]),
        ('["O\'Brien.png","light.png"]', ["O'Brien.png", "light.png"]),
        ("'5\" disk, old','b'", ['5" disk, old', "b"]),
    ],
)
def test_list_when_other_quote_is_text_then_kept(text: str, expected: list[str]) -> None:
    assert convert(text, list[str]) == expected
