# this_file: tests/test_files.py
"""Output safety at the plugin boundary."""

import errno
import os
import shutil
import stat
import subprocess
import sys
from pathlib import Path
from typing import Any, BinaryIO
from unittest.mock import patch

import pytest

from twat.common.files import atomic_output, check_output


def test_import_without_plugin_dependencies() -> None:
    subprocess.run(
        [
            sys.executable,
            "-c",
            "import sys, twat.common.files; assert not {'fire','rich','loguru','pydantic'} & sys.modules.keys()",
        ],
        check=True,
    )


@pytest.mark.parametrize("alias", ["resolved", "symlink", "hardlink", "case"])
def test_check_output_rejects_input_aliases(tmp_path: Path, alias: str, monkeypatch: pytest.MonkeyPatch) -> None:
    source = tmp_path / "source"
    output = tmp_path / "other"
    if alias == "resolved":
        output = tmp_path / "subdir" / ".." / "source"
    else:
        source.touch()
        if alias == "symlink":
            output.symlink_to(source)
        elif alias == "hardlink":
            output.hardlink_to(source)
        else:
            output = tmp_path / "SOURCE"
            if not output.exists():
                output.touch()
                monkeypatch.setattr(os.path, "samefile", lambda a, b: str(a).lower() == str(b).lower())
    with pytest.raises(ValueError):
        check_output(output, [tmp_path / "missing", source], overwrite=True)


@pytest.mark.parametrize("dangling", [True, False])
@pytest.mark.parametrize("overwrite", [False, 1, "true", "false"])
def test_check_output_requires_true(tmp_path: Path, dangling: bool, overwrite: Any) -> None:
    out = tmp_path / "out"
    if dangling:
        out.symlink_to(tmp_path / "missing")
    else:
        out.touch()
    with pytest.raises(FileExistsError) as error:
        check_output(str(out), overwrite=overwrite)
    assert (error.value.errno, error.value.filename) == (errno.EEXIST, str(out))
    assert check_output(str(out), overwrite=True) == out


def test_atomic_output_creates_parents_and_publishes_with_normal_mode(tmp_path: Path) -> None:
    out = tmp_path / "new" / "dir" / "a.b.wav"
    assert check_output(str(out)) == out
    assert not out.parent.exists()
    reference = tmp_path / "normal"
    reference.write_bytes(b"")
    with patch("os.umask", side_effect=AssertionError), patch("os.link", wraps=os.link) as link:
        with atomic_output(str(out)) as temp:
            assert temp.parent == out.parent and temp.suffix == ".wav" and temp.is_file()
            temp.write_bytes(b"new")
            temp.chmod(0o600)
            assert not out.exists()
        link.assert_called_once_with(temp, out)
    assert list(out.parent.iterdir()) == [out]
    assert out.read_bytes() == b"new"
    assert stat.S_IMODE(out.stat().st_mode) == stat.S_IMODE(reference.stat().st_mode)


def test_overwrite_replaces_and_preserves_mode(tmp_path: Path) -> None:
    out = tmp_path / "result"
    out.write_bytes(b"old")
    out.chmod(0o640)
    with patch("os.replace", wraps=os.replace) as replace:
        with atomic_output(out, overwrite=True) as temp:
            temp.write_bytes(b"new")
            assert temp.suffix == "" and out.read_bytes() == b"old"
        replace.assert_called_once_with(temp, out)
    assert out.read_bytes() == b"new" and not temp.exists()
    assert stat.S_IMODE(out.stat().st_mode) == 0o640


@pytest.mark.parametrize("stage", ["body", "replace"])
def test_failure_keeps_original_and_cleans_up(tmp_path: Path, stage: str) -> None:
    out = tmp_path / "out"
    out.write_text("old")
    failure = OSError(errno.ENOSPC, "full", str(out))
    with patch("os.replace", side_effect=failure), pytest.raises(OSError) as exc:
        with atomic_output(out, overwrite=True) as temp:
            temp.write_text("new")
            if stage == "body":
                raise failure
    assert exc.value is failure
    assert out.read_text() == "old" and list(tmp_path.iterdir()) == [out]


def test_atomic_output_checks_before_yield_and_rechecks_inputs(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    source, out = tmp_path / "source", tmp_path / "out"
    source.write_text("original")
    with pytest.raises(ValueError), atomic_output(source, inputs=[source], overwrite=True):
        pytest.fail("Writing must not start")
    chmod = Path.chmod

    def race(path: Path, mode: int) -> None:
        chmod(path, mode)
        out.hardlink_to(source)

    with pytest.raises(ValueError), atomic_output(out, inputs=iter([source]), overwrite=True) as temp:
        temp.write_text("new")
        temp.chmod(0o700)
        monkeypatch.setattr(Path, "chmod", race)
    assert out.samefile(source) and not temp.exists()


def test_late_destination_is_rejected_before_link(tmp_path: Path) -> None:
    out = tmp_path / "out"
    with patch("os.link", side_effect=AssertionError), pytest.raises(FileExistsError), atomic_output(out) as temp:
        out.write_text("racer")
    assert out.read_text() == "racer" and not temp.exists()


@pytest.mark.parametrize("link", [Path.symlink_to, Path.hardlink_to])
def test_staged_link_cannot_change_input_mode(tmp_path: Path, link: Any) -> None:
    source, out = tmp_path / "source", tmp_path / "out"
    source.write_text("original")
    source.chmod(0o700)
    with pytest.raises(ValueError), atomic_output(out, inputs=[source]) as temp:
        temp.unlink()
        link(temp, source)
    assert stat.S_IMODE(source.stat().st_mode) == 0o700
    assert list(tmp_path.iterdir()) == [source]


@pytest.mark.parametrize("code", [errno.EOPNOTSUPP, errno.ENOTSUP, errno.EPERM, errno.EMLINK, errno.ENOSYS])
def test_no_hard_links_uses_exclusive_copy(tmp_path: Path, code: int) -> None:
    out = tmp_path / "out"
    with patch("os.link", side_effect=OSError(code, "no links")), atomic_output(out) as temp:
        temp.write_bytes(b"payload")
    assert out.read_bytes() == b"payload" and not temp.exists()


def test_link_error_propagates(tmp_path: Path) -> None:
    out = tmp_path / "out"
    failure = OSError(errno.EIO, "disk error", str(out))
    with patch("os.link", side_effect=failure), pytest.raises(OSError) as exc, atomic_output(out) as temp:
        temp.write_text("new")
    assert exc.value is failure and not list(tmp_path.iterdir())


@pytest.mark.parametrize("race", ["before", "during", "none"])
def test_exclusive_copy_removes_only_its_own_partial_file(tmp_path: Path, race: str) -> None:
    out = tmp_path / "out"

    def no_links(src: Path, dst: Path) -> None:
        if race == "before":
            dst.write_text("racer")
        raise OSError(errno.EOPNOTSUPP, "no links")

    def fail_copy(reader: BinaryIO, writer: BinaryIO) -> None:
        writer.write(b"partial")
        if race == "during":
            out.unlink()
            out.write_text("racer")
        raise OSError(errno.ENOSPC, "full", str(out))

    with patch("os.link", no_links), patch.object(shutil, "copyfileobj", fail_copy), pytest.raises(OSError) as exc:
        with atomic_output(out) as temp:
            temp.write_text("new")
    assert exc.value.errno == (errno.EEXIST if race == "before" else errno.ENOSPC)
    assert exc.value.filename == str(out) and not temp.exists()
    if race == "none":
        assert not out.exists()
    else:
        assert out.read_text() == "racer"
