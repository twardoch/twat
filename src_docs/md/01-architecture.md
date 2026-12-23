<!-- this_file: src_docs/md/01-architecture.md -->

# How plugins load

With `twat-text` installed, these names refer to the same module.

```python
import twat
import twat_text

assert twat.text is twat_text
```

The plugin registers a short name in its `pyproject.toml`.

```toml
[project.entry-points."twat.plugins"]
text = "twat_text"
```

Installation makes that entry point visible to `importlib.metadata`.
Adding the plugin’s source directory to the Python search path alone
doesn’t register it.

## Python and shell access

```mermaid
flowchart TD
    A["twat.text"] --> B["twat.__getattr__('text')"]
    C["twat text clean --help"] --> D["Set sys.argv to ['twat.text', 'clean', '--help']"]
    B --> E["Find text in twat.plugins"]
    D --> E
    E --> F["EntryPoint.load() imports twat_text"]
    F --> G["Python access adds sys.modules['twat.text'] and returns the module"]
    F --> H["CLI dispatch calls twat_text.main()"]
```

Python attribute access looks up the entry point each time. Python’s import
cache lets repeated loads reuse the module. A missing registration, a target
that isn’t a module or a failed import raises `twat.common.exceptions.PluginError`.

The CLI calls the module’s `main()` with the remaining arguments in
`sys.argv`. It exits with status 1 if the plugin is missing, fails to
load or lacks a callable `main`. A plugin can set its own exit status by
raising `SystemExit`. A normal return counts as success.

## Inspect the environment

| Python function | Shell command | Result |
| --- | --- | --- |
| `twat.iter_plugins()` | `twat --list` | Sorted, unique names registered in `twat.plugins` |
| `twat.iter_available_plugins()` | `twat --available` | Installed `twat` and `twat-*` distributions, versions and plugin names |
| `twat.doctor()` | `twat --doctor` | Import result for each registered entry point |

The first two read metadata only. The doctor imports each target and checks
that it resolves to a module. It doesn’t call `main()` or exercise optional
features.
