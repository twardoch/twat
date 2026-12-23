<!-- this_file: src_docs/md/index.md -->

# twat

Clean up a line of text in your shell, then use the same function in Python.

In an active Python 3.12 or newer environment, install the host and the text
plugin together.

```bash
uv pip install 'twat>=3.0.0' 'twat-text>=3.0.0'
```

```console
$ twat --list
text
$ twat text clean '  Hello   world!  '
Hello world!
```

```python
import twat

assert twat.text.clean_text("  Hello   world!  ") == "Hello world!"
```

The host reads installed package metadata to find plugins. You can install
any of the [19 plugins](04-plugins.md) separately. A host extra such as
`twat[text]` also requests the plugin’s `all` extra, which includes
dependencies for optional features.

- [Commands and shell completion](03-cli-and-completions.md) shows how to
  check which plugins load and find their commands.
- [How plugins load](01-architecture.md) traces `twat.text` to its Python module.
- [Writing a plugin](02-plugin-authoring.md) walks through registration,
  argument handling and safe file output.
