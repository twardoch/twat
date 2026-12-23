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

_MAX_NAME = 255
_ERROR_INVALID_NAME = 123  # Windows, for a link target it cannot parse, such as "dir/file"
_NO_LINKS = {errno.EOPNOTSUPP, errno.ENOTSUP, errno.EPERM, errno.EMLINK, errno.ENOSYS}
type _Inputs = str | Path | Iterable[str | Path]


def _sources(inputs: _Inputs) -> tuple[Path, ...]:
    if isinstance(inputs, str | Path):
        inputs = (inputs,)
    return tuple(Path(source).absolute() for source in inputs)


def _same_file(target: Path, source: Path) -> bool:
    try:
        return os.path.samefile(target, source)
    except FileNotFoundError:
        return False


def _checked_target(target: Path, sources: tuple[Path, ...], *, overwrite: bool) -> Path:
    try:
        resolved = target.resolve(strict=target.is_symlink())
    except OSError as exc:
        if not isinstance(exc, FileNotFoundError) and getattr(exc, "winerror", None) != _ERROR_INVALID_NAME:
            raise
        raise FileExistsError(errno.EEXIST, "Output is a dangling symlink", str(target)) from None
    for source in sources:
        if source.resolve() == resolved or _same_file(resolved, source):
            message = f"Output is also an input: {target}"
            raise ValueError(message)
    try:
        mode = resolved.stat().st_mode
    except FileNotFoundError:
        return resolved
    if stat.S_ISDIR(mode):
        raise IsADirectoryError(errno.EISDIR, "Output is a directory", str(target))
    if not stat.S_ISREG(mode):
        message = f"Output must be a regular file: {target}"
        raise ValueError(message)
    if overwrite is not True:
        raise FileExistsError(errno.EEXIST, "Output exists (use --overwrite)", str(target))
    if os.name == "nt" and not mode & stat.S_IWRITE:
        # Windows cannot replace it. Refuse before the caller starts its work.
        raise PermissionError(errno.EACCES, "Output is read-only", str(target))
    return resolved


def check_output(output: str | Path, inputs: _Inputs = (), *, overwrite: bool = False) -> Path:
    """Reject input aliases and unapproved replacements without creating anything."""
    target = Path(output)
    _checked_target(target, _sources(inputs), overwrite=overwrite)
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


def _publish(temp: Path, target: Path, *, overwrite: bool) -> None:
    try:
        if overwrite is True:
            os.replace(temp, target)
        else:
            os.link(temp, target)
    except OSError as exc:
        if overwrite is not True and exc.errno in _NO_LINKS:
            _copy_exclusive(temp, target)
            return
        exc.filename = str(target)
        del exc.filename2
        raise


def _remove(temp: Path) -> None:
    try:
        temp.unlink(missing_ok=True)
    except PermissionError:
        # Windows cannot delete a read-only file. Never change the mode of another link's file.
        if os.name != "nt" or temp.lstat().st_nlink > 1:
            raise
        temp.chmod(stat.S_IWRITE)
        temp.unlink()


@contextmanager
def atomic_output(output: str | Path, *, inputs: _Inputs = (), overwrite: bool = False) -> Iterator[Path]:
    """Stage a sibling file. Exclusive copies can be visible before they finish."""
    sources = _sources(inputs)
    requested = Path(output).absolute()
    target = _checked_target(requested, sources, overwrite=overwrite)
    requested.parent.mkdir(parents=True, exist_ok=True)
    temp = target.with_name(f".twat-{uuid4().hex}{requested.suffix}")
    # Exclusive creation lets the kernel apply the umask without changing it.
    try:
        handle = temp.open("xb")
    except OSError as exc:
        # Windows reports a long name as EINVAL, which also covers invalid characters.
        too_long = exc.errno == errno.ENAMETOOLONG or (os.name == "nt" and len(temp.name) > _MAX_NAME)
        if not too_long or not requested.suffix:
            raise
        temp = temp.with_suffix("")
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
        if _checked_target(requested, sources, overwrite=overwrite) != target:
            message = f"Output target changed while writing: {requested}"
            raise ValueError(message)
        _publish(temp, target, overwrite=overwrite)
    finally:
        _remove(temp)
