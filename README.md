<!-- this_file: README.md -->

# twat

Clean up text in the shell and use the same function in Python. Install the
plugins you need and reach them all through `twat`.

In an active Python 3.12 or newer environment, install the host and the text
plugin with its core dependencies.

```bash
uv pip install 'twat>=3.0.0' 'twat-text>=3.0.0'
```

```console
$ twat text clean '  Hello   world!  '
Hello world!
```

```python
import twat

assert twat.text.clean_text("  Hello   world!  ") == "Hello world!"
```

## Choose what to install

The [plugin guide](src_docs/md/04-plugins.md) lists all 19 packages, from
audio and font tools to file uploads and web search.

| Requirement | What you get |
| --- | --- |
| `twat` | The host, discovery commands and shared Python utilities |
| `twat-text` | The text plugin and its required dependencies, including the host |
| `twat[text]` | The text plugin with its `all` extra, including LLM support |
| `twat[all]` | All 19 plugins, each with its own `all` extra |

Extras can pull in large dependencies. Some features also need external
programs, platform support or provider credentials. You can ask a command
for help before configuring those.

Upgrading from 2.x? Read the [migration notes](CHANGELOG.md#300) before
updating scripts. Upgrade the host and plugins together.

## Find a command

```bash
twat --list
twat --available
twat --doctor
twat text clean --help
```

The first two commands read installed package metadata. The third imports
each plugin and returns a nonzero exit status if any import fails. It
doesn’t test provider access.

Plugins register modules under the `twat.plugins` entry point group.
The host loads `twat_text` when you access `twat.text` or run `twat text`.
A standalone command can expose a different set of operations. See
[commands and shell completion](src_docs/md/03-cli-and-completions.md).

The [documentation site](https://code.twardoch.com/twat/) has the same guides. The packages are tested on
Linux and Windows. Each has its own version number, so `twat` and a plugin can differ in the last digit.

## Develop a plugin

Start with the [file counter example](src_docs/md/02-plugin-authoring.md).
It covers registration, argument conversion and safe output handling.
[How plugins load](src_docs/md/01-architecture.md) traces a command from
the shell to the plugin’s Python module.

[MIT license](LICENSE)
