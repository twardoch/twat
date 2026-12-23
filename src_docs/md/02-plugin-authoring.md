<!-- this_file: src_docs/md/02-plugin-authoring.md -->

# Writing a plugin

No SDK, no base class, no registration call. A `twat` plugin is a normal Python
package with **one extra line** in `pyproject.toml`.

## 1. Package structure

```text
twat-myplugin/
├── src/
│   └── twat_myplugin/
│       ├── __init__.py   # Public API — everything here becomes twat.myplugin.*
│       └── __main__.py   # CLI handler — must expose main()
├── pyproject.toml
└── README.md
```

## 2. Register the entry point

This is the only `twat`-specific line in your entire package:

```toml
[project.entry-points."twat.plugins"]
myplugin = "twat_myplugin"
```

To also get a standalone `twat-myplugin` console command, add:

```toml
[project.scripts]
twat-myplugin = "twat_myplugin:main"
```

## 3. Expose your API (`__init__.py`)

```python
from importlib import metadata

try:
    __version__ = metadata.version(__name__)
except metadata.PackageNotFoundError:
    __version__ = "0.0.0-dev"

def do_something() -> str:
    return "result"

# The CLI dispatcher calls plugin.main() — expose it here.
try:
    from .__main__ import main
except ImportError:
    def main() -> None:
        pass

__all__ = ["do_something", "main", "__version__"]
```

## 4. Handle CLI calls (`__main__.py`)

The host rewrites `sys.argv[0]` to `twat.myplugin` and forwards every argument.
Use `run_cli` from the host package for both entry points. It checks the whole
command line before calling your function. Collections and generators use
Fire's output format. For a result such as a dataclass, the launcher prints
`str(result)`. Returning `None` prints nothing.

```python
from twat.common.cli import run_cli

def scan(folder: str, *, recursive: bool = False) -> str:
    return f"Scanning {folder} (recursive={recursive})"

def main() -> None:
    run_cli({"scan": scan}, name="twat-myplugin")

if __name__ == "__main__":
    main()
```

`twat myplugin scan --recursive 2024_01` keeps the folder name intact and
turns recursion on. Use `--norecursive` or `--recursive=false` to turn it off.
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

```bash
pip install -e .
twat --list        # myplugin should appear
twat --doctor      # [OK] myplugin -> twat_myplugin
twat myplugin --help
```

!!! tip "Keep imports lazy"
The host imports your package only when it is first used, so heavy
dependencies (Pillow, ffmpeg bindings, network clients) should be imported
*inside* the functions that need them — not at module top level. That keeps
`twat --help` and `--list` instant across the whole ecosystem.
