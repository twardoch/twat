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
command line before calling your function and prints results with Fire.

```python
from twat.common.cli import run_cli

def scan(folder: str, *, recursive: bool = False) -> str:
    return f"Scanning {folder} (recursive={recursive})"

def main() -> None:
    run_cli({"scan": scan}, name="twat-myplugin")

if __name__ == "__main__":
    main()
```

`twat myplugin scan 2024_01 --recursive=false` keeps the folder name intact
and passes the boolean `False`. Use `--recursive` to enable it or `--norecursive`
to disable it. Help (`-h` or `--help`) never runs the command. Put literal
arguments for a child tool after `--` and receive them with `*args: str`.

You can also pass a single function, nested command dictionaries, or a class
or instance with public methods. Async commands work too. Use `argv=` to
pass an explicit sequence without the program name. For a traceback, pass
`--verbose` or set `TWAT_DEBUG=1`.

### Choose parameter types

- `Path`, `Path | None`, `list[Path]` and `*args: Path` give the command
  `Path` objects. Use `str | Path` to keep CLI input as text.
- `list`, `tuple`, `list[str]` and `list[str] | None` split comma-separated
  text into strings. Quote a value such as `'[a,b]'` in the shell. A tuple
  annotation produces a tuple.
- With `str | list[str]`, `'a,b'` stays one string and `'[a,b]'` becomes
  two items. This lets a single filename contain commas.
- Fire parses `Any` and extra options captured by `**kwargs`. If parsing
  fails, the command receives the original text. A `dict` parameter requires
  a dictionary such as `'{quality:90}'`. Invalid input such as `'{{}}'`
  exits with status 2 before the command runs.

Name the required extra in any `ImportError` you raise. By default the
launcher reports that message or an `OSError` on one line and exits with
status 1. A broken pipe ends quietly with status 0.

## 5. Publish an output file

Use `check_output` for a dry run and `atomic_output` for the actual write.
Both accept strings and paths. Pass every input so the plugin can protect it.

```python
from pathlib import Path

from twat.common.files import atomic_output, check_output

def uppercase(source: Path, output: Path, *, overwrite: bool = False, dry_run: bool = False) -> Path:
    if dry_run:
        return check_output(output, [source], overwrite=overwrite)
    with atomic_output(output, inputs=[source], overwrite=overwrite) as temp:
        temp.write_text(source.read_text(encoding="utf-8").upper(), encoding="utf-8")
    return output
```

An input alias raises `ValueError`, even with `overwrite=True`. This includes
hard links, symlinks and case aliases on case-insensitive volumes. An existing
destination or dangling symlink raises `FileExistsError` unless `overwrite`
is the boolean `True`.

The context manager creates missing parents and yields an empty sibling file
with the output suffix. Finish writing and validating it inside the block.
An exception discards the temporary file. On success the helper rechecks the
destination, then publishes. New files get the usual permissions under the
process umask. Replacements use `os.replace` and retain the previous mode.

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
