# this_file: src/twat/common/files.py
"""Preflight and publish a plugin's single output file."""

import errno
import os
import shutil
import stat
from collections.abc import Iterable, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from uuid import uuid4

_NO_LINKS = {errno.EOPNOTSUPP, errno.ENOTSUP, errno.EPERM, errno.EMLINK, errno.ENOSYS}


def _same_file(target: Path, source: Path) -> bool:
    try:
        return os.path.samefile(target, source)
    except FileNotFoundError:
        return False


def check_output(output: str | Path, inputs: Iterable[str | Path] = (), *, overwrite: bool = False) -> Path:
    """Reject input aliases and unapproved replacements without creating anything."""
    target = Path(output)
    resolved = target.resolve()
    for source in map(Path, inputs):
        if source.resolve() == resolved or _same_file(target, source):
            message = f"Output is also an input: {target}"
            raise ValueError(message)
    if overwrite is not True:
        with suppress(FileNotFoundError):
            target.lstat()
            raise FileExistsError(errno.EEXIST, "Output exists (use --overwrite)", str(target))
    return target


def _copy_exclusive(temp: Path, target: Path) -> None:
    """Clean up a failed copy only while our file still owns the name."""
    created = None
    try:
        with temp.open("rb") as reader, target.open("xb") as writer:
            created = os.fstat(writer.fileno())
            shutil.copyfileobj(reader, writer)
    except BaseException:
        with suppress(OSError):
            if created is not None and os.path.samestat(created, target.lstat()):
                target.unlink()
        raise


@contextmanager
def atomic_output(output: str | Path, *, inputs: Iterable[str | Path] = (), overwrite: bool = False) -> Iterator[Path]:
    """Stage a sibling file. Exclusive copies can be visible before they finish."""
    sources = tuple(inputs)
    target = check_output(output, sources, overwrite=overwrite)
    target.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".twat-{uuid4().hex}{target.suffix}")
    # Exclusive creation lets the kernel apply the umask without changing it.
    handle = temp.open("xb")
    try:
        with handle:
            mode = stat.S_IMODE(os.fstat(handle.fileno()).st_mode)
        if overwrite is True and target.is_file():
            temp.chmod(0o600)
        yield temp
        if overwrite is True:
            with suppress(FileNotFoundError):
                mode = stat.S_IMODE(target.stat().st_mode)
        staged = temp.lstat()
        if not stat.S_ISREG(staged.st_mode) or staged.st_nlink > 1:
            message = f"Expected a regular file with no other links at {temp}"
            raise ValueError(message)
        if stat.S_IMODE(staged.st_mode) != mode:
            temp.chmod(mode)
        check_output(target, sources, overwrite=overwrite)
        if overwrite is True:
            os.replace(temp, target)
        else:
            try:
                os.link(temp, target)
            except OSError as exc:
                if exc.errno not in _NO_LINKS:
                    raise
                _copy_exclusive(temp, target)
    finally:
        temp.unlink(missing_ok=True)
