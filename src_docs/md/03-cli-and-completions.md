<!-- this_file: src_docs/md/03-cli-and-completions.md -->

# Commands and shell completion

Find a plugin, then ask for help with a specific command. This example uses
an environment with just the [text plugin](index.md).

```console
$ twat --list
text
$ twat --doctor
[OK] text -> twat_text
```

```bash
twat --help
twat text --help
twat text clean --help
```

The first word after `twat` selects the plugin. The host forwards all
remaining arguments, including `--help`, to that plugin.

## Check an installation

- `twat --list` shows registered plugin names, one per line.
- `twat --available` prints three tab-separated fields per installed
  `twat` or `twat-*` distribution. The fields are package name, version and
  plugin name. A dash in the last column means the package registers no
  plugin. Expect a dash for the host. `twat --list --available` gives the same
  result.
- `twat --doctor` imports the registered plugins. It prints `[FAIL]` and
  the error for each broken import, then exits with status 1 if any failed.
  An empty plugin list counts as success.

## Use a shortcut

The text plugin exposes the same cleaning function three ways.

```bash
twat text clean '  Hello   world!  ' --lowercase
twat-text clean '  Hello   world!  ' --lowercase
twat-text-clean '  Hello   world!  ' --lowercase
```

All three print `hello world!`. Shortcuts vary by package. For example,
the text plugin also offers `chunk`, `convert` and `rewrite` through the
host dispatcher. Its standalone dispatcher omits those commands.

## Generate shell completion

Type `twat-` and press Tab at the start of a command to use your shell’s
normal executable completion. To inspect the completion script for the
`twat` dispatcher, choose your shell.

```bash
twat --completions bash
twat --completions zsh
twat --completions fish
```

Save the output in a completion directory your shell loads. Use the filename
`twat` for Bash, `_twat` for Zsh or `twat.fish` for Fish. Start a new shell
and regenerate the file whenever you add or remove packages.

The generated suggestions come from installed console script names such as
`twat-text-clean`. For the short names that work after `twat`, use
`twat --list`.
