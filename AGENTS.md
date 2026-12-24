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

The Windows workflow is manual. It runs the tests of all 20 packages against the current host:
`gh workflow run windows.yml -R twardoch/twat --ref main`. If Hatch reports missing `twat` features in a
plugin, its environment is old: run `uvx hatch env prune`.

Use the [authoring guide](src_docs/md/02-plugin-authoring.md) for a
runnable plugin example. Keep credentials, private paths and provider
calls out of tests and documentation.

## Release checks

**Pushing a `vX.Y.Z` tag publishes to PyPI**, in this repository and in every plugin. A published version
cannot be replaced. `uvx gitnextver` commits everything in the folder, tags the next patch version and pushes
both, so check `git status` first and date the entry in `CHANGELOG.md`. Packages have their own patch versions.
Raise a plugin's lower bound here only if the host needs the newer version.

To release all packages under one version, `./publish-all.sh --dry-run vX.Y.Z` checks each repository without
dispatching a release. The controller runs the release from clean
`main` checkouts. The MCP canary goes first, then the host and the
remaining plugins. If a dispatch is unconfirmed, check the workflow and
both PyPI endpoints before trying again.
