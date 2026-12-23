<!-- this_file: src_docs/md/02-plugin-authoring.md -->

# Writing a plugin

Give a file counter a Python API and a shell command. The host
discovers both from one entry point.

## 1. Package structure

```text
twat-myplugin/
├── src/
│   └── twat_myplugin/
│       ├── __init__.py
│       └── __main__.py
└── pyproject.toml
```

## 2. Register the entry point

In `pyproject.toml`, point the `twat.plugins` entry at the module.
The separate console script points at a callable.

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "twat-myplugin"
version = "1.0.0"
requires-python = ">=3.12"
dependencies = ["twat>=3.0.0"]

[project.entry-points."twat.plugins"]
myplugin = "twat_myplugin"

[project.scripts]
twat-myplugin = "twat_myplugin.__main__:main"
```

## 3. Expose your API (`__init__.py`)

```python
# this_file: src/twat_myplugin/__init__.py
from pathlib import Path

__all__ = ["count", "main"]

def count(folder: Path, *, recursive: bool = False) -> int:
    """Count regular files in a directory."""
    entries = folder.rglob("*") if recursive else folder.iterdir()
    return sum(entry.is_file() for entry in entries)

def main() -> None:
    from .__main__ import main as dispatch

    dispatch()
```

The host calls the package’s `main()`. Import the dispatcher there so Python
code can use `twat.myplugin.count` without loading CLI dependencies.

## 4. Handle CLI calls (`__main__.py`)

```python
# this_file: src/twat_myplugin/__main__.py
from twat.common.cli import run_cli
from twat_myplugin import count

def main() -> None:
    run_cli({"count": count}, name="twat-myplugin")

if __name__ == "__main__":
    main()
```

`run_cli` checks the arguments before calling your function. It uses Fire’s
formatting for collections and generators, prints a dataclass as text and
prints nothing for `None`.

For a directory named `2024_01`, `twat myplugin count --recursive 2024_01`
keeps the name intact and turns recursion on. Use `--norecursive` or
`--recursive=false` to turn it off.
A boolean switch consumes the next word only for `true` or `false`, in any
case. The words `yes`, `no`, `on`, `off`, `0` and `1` in that position cause a
usage error. For a folder named `no`, use `--recursive=true no`.

Before `--`, any of `-h`, `-help`, `--help` and `--help=anything` shows help
without running the command. Select the command first, then put literal
arguments for a child tool after `--` and receive them with `*args: str`.
Use full option names. Hyphens and underscores are interchangeable.
Even with `**kwargs`, an undeclared `--no-NAME` is an error.

You can also pass a single function, nested command dictionaries, or a class
or instance with public methods. For a class that needs constructor arguments,
pass an instance. Wrap partials and callable objects in functions. Async
commands work too. Use `argv=` to pass an explicit sequence without the program
name. For a traceback, pass `--verbose` or set `TWAT_DEBUG=1`. The launcher
consumes `--verbose` unless the command declares a `verbose` parameter.
`run_cli` sends Loguru messages to stderr at WARNING and above (DEBUG and
above with `--verbose` or `TWAT_DEBUG=1`) unless the command reconfigures Loguru.

### Choose parameter types

- `Path`, `Path | None`, `list[Path]` and `*args: Path` give the command
  `Path` objects. Use `str | Path` to keep CLI input as text.
- `list`, `Sequence` and `Iterable` produce lists. `tuple`, `set` and
  `frozenset` produce their respective types. Items are converted individually,
  including `Literal` choices and enum values. A fixed tuple such as
  `tuple[str, int]` requires exactly two items of the specified types.
- Use `--paths='a, b'` for two paths named `a` and ` b`. One matching outer
  pair of square brackets is optional. Parentheses are literal for lists.
  Use CSV quotes inside shell quotes for commas, as in
  `--paths='["(draft)","a,b"]'`. In a mix of quoted and unquoted items,
  write `'a,"b,c"'` without a space before the opening quote. Use one quote
  style throughout and double a matching quote to include it in a field.
  Stray quotes and empty path items are invalid. Supply one CSV record,
  optionally ending in LF, CR or CRLF. Each repeated positional argument
  stays together, even when it contains commas.
- Number and boolean items ignore surrounding spaces, as in
  `--box='0, 0, 10, 10'`. Text and path items keep those spaces.
- A union containing `str` keeps scalar input exactly as typed, including
  `007`, `false` and `None`. Brackets can select a collection. With
  `str | list[Path]`, `'a,b'` stays one string and `'[a,b]'` becomes two paths.
- A `dict` option requires a JSON object, as in `--params='{"quality":90}'`.
  Quote keys with double quotes and omit trailing commas.
- For `Any` and unannotated `**kwargs`, `true` and `false` become
  booleans in any case. JSON objects and arrays preserve booleans and turn
  `null` into `None`. Fire parses other literals and leaves unparseable text
  alone.

Import parameter types at runtime. The launcher checks every parameter when
you select a command, even when you omit an option. An unsupported or
unresolved annotation names the parameter and exits with status 2. Help
still works. Return types can stay under `TYPE_CHECKING`.

If conversion fails, the error names the option and its expected type
and shows only the failing value. This also applies to typed `**kwargs`.

Name the required extra in any `ImportError` you raise. By default the
launcher reports that message, OS errors and subprocess failures on one line
and exits with status 1. This includes any `BrokenPipeError` raised by the
command, even when writing to stdout. Only a broken pipe while the launcher
prints or flushes a result or help page ends quietly with status 0.

## 5. Publish an output file

Use `check_output` for a dry run and `atomic_output` for the actual write.
Both accept one input as a string or `Path`, or an iterable of inputs.
Pass every input so the plugin can protect it.

```python
from pathlib import Path

from twat.common.files import atomic_output, check_output

def uppercase(source: Path, output: Path, *, overwrite: bool = False, dry_run: bool = False) -> Path:
    if dry_run:
        return check_output(output, source, overwrite=overwrite)
    with atomic_output(output, inputs=source, overwrite=overwrite) as temp:
        temp.write_text(source.read_text(encoding="utf-8").upper(), encoding="utf-8")
    return output
```

An input alias raises `ValueError`, even with `overwrite=True`. This includes
hard links, symlinks and case aliases on case-insensitive volumes. Directories
raise `IsADirectoryError`. Pipes, devices and sockets raise `ValueError`.
Dangling symlinks always raise `FileExistsError`. An existing regular file
requires the boolean `overwrite=True`. For a symlink to a regular file, the
helper checks and atomically replaces the target in its own directory. The
link stays in place. `check_output` returns the requested path.

The context manager creates missing parents and yields an absolute path to
an empty temporary file beside the target. It keeps the requested suffix
unless the temporary name would be too long. **A successful block publishes
even a zero-byte file.** If empty output means failure, check
`temp.stat().st_size` and raise inside the block. An exception discards the
temporary file and leaves created directories in place. On success the helper
rechecks the destination before publishing. New files get the usual permissions
under the process umask. Replacements use `os.replace` and retain the previous mode.

Without overwrite, a hard link publishes the complete file exclusively.
On filesystems without hard links, such as exFAT, the helper creates the
destination exclusively and copies the data. Readers may see a partial copy.
If copying fails, the helper removes the incomplete file only if it still
owns that directory entry.

## Naming conventions

| Thing            | Convention                     | Example         |
| ---------------- | ------------------------------ | --------------- |
| pip package      | `twat-<name>` with hyphens     | `twat-myplugin` |
| entry-point name | lowercase, no prefix           | `myplugin`      |
| Python module    | `twat_<name>` with underscores | `twat_myplugin` |

The entry-point name becomes both the attribute on `twat` and the subcommand in
the CLI. Keep the three aligned and there is nothing else to wire up.

## Verify your plugin

From the package root in an active virtual environment, install the plugin
and check both routes to the counter.

```bash
uv pip install -e .
twat --list
twat --doctor
twat myplugin count --help
twat myplugin count src --recursive
twat-myplugin count src --recursive
```

Look for `myplugin` in the list and `[OK] myplugin -> twat_myplugin` in
the import report. Both commands should count the same files.

Keep heavy optional imports inside the functions that use them. Check that
help and the import report still work with only core dependencies.
