<!-- this_file: AGENTS.md -->

# Working on twat

This repository holds the Python 3.12+ host. The 19 plugins under
`plugins/repos/` are separate Git repositories. Keep host changes here
and check a plugin’s own guidance before working there. The
[plugin guide](src_docs/md/04-plugins.md) lists the packages and commands.

- `src/twat/__init__.py` discovers installed `twat.plugins` entry points,
  loads modules for attribute access and calls their `main()` for the CLI.
  Listing reads metadata. The doctor imports plugins.
- `src/twat/common/` provides the shared CLI, file helpers, logging and
  exceptions. Test changes against the affected callers. Keep imports and
  help offline and independent of optional backends.
- Keep types and `this_file` paths current. Hatch VCS writes
  `src/twat/__version__.py` at build time. Leave it generated.
- Edit `src_docs/md/` and `src_docs/mkdocs.yaml` together. Follow
  [STYLE_GUIDE.md](STYLE_GUIDE.md). The site in `docs/` is generated.
- Keep plugin extras and the release order in sync with plugin manifests.
  Run the release tests with all 19 checkouts to check dependency order.
  Tests use fake commands. A real dry run reads remote Git refs and PyPI.

## Check the host

```bash
uvx hatch test
uvx ruff check src tests
uvx ruff format --check src tests
```

Use the [authoring guide](src_docs/md/02-plugin-authoring.md) for a
runnable plugin example. Keep credentials, private paths and provider
calls out of tests and documentation.

## Release checks

`./publish-all.sh --dry-run v3.0.0` checks each repository without
dispatching a release. The controller runs the release from clean
`main` checkouts. The MCP canary goes first, then the host and the
remaining plugins. If a dispatch is unconfirmed, check the workflow and
both PyPI endpoints before trying again.
