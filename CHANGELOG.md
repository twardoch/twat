---
this_file: CHANGELOG.md
---

# Changelog

## [Unreleased]

## [3.0.3] - 2026-12-24

### Documentation

- The code is the same as in the previous version.
- `AGENTS.md` explains the Windows tests and how a tag publishes a package. Every plugin now has its own `AGENTS.md`.
- `README.md` links to the documentation site, and the plugin guide says how `twat-video` treats uneven clips.
- The planning files list only open work, in the repository it belongs to.

## [3.0.2] - 2026-12-23

- Redirected or piped output and errors use UTF-8 even when the system encoding differs, unless `PYTHONIOENCODING` is set. On Windows, `twat-text --help > help.txt` failed with `'charmap' codec can't encode character`.
- A command started with its standard error closed (`2>&-`) now runs instead of failing silently. Its errors do not end up in standard output.
- On Windows, printing a result or help into a pipe that its reader closes early now ends quietly instead of printing `[Errno 22] Invalid argument`.
- On Windows, replacing a read-only output with `--overwrite` is refused before any work starts, with the message `Output is read-only`. A failed write no longer leaves a read-only `.twat-*` file behind.
- On Windows, an output with a very long suffix can be written, and an output link that Windows cannot follow is reported as a dangling symlink.

## [3.0.1] - 2026-12-23

- A command started with its standard output closed (`>&-`) now shows its error instead of a traceback.
- The `mcp` and `all` extras now require `twat-mcp` 3.0.0 or later.

## [3.0.0]

Upgrade the host and plugins together on Python 3.12 or newer. Each host
plugin extra now requires its sibling at version 3.0.0 or later,
except `mcp`, which accepts any version. The new
`mcp` extra brings the total to 19. The `all` extra contains only plugins.

### Migrating the host

- Replace calls to `twat-cleanup` and imports from `twat.dev`. Both are gone.
  Run project checks separately and review changes before staging them.
- Use full option names. The shared launcher rejects repeated options and
  ambiguous abbreviations before dispatch. Spell boolean values `true` or
  `false` in any case. Pass dictionaries as JSON objects. Paths and prompts
  such as `00112233` keep their spelling.
- Read results from stdout and diagnostics from stderr. Object results
  print as text. Closing a pipe during help or result output exits cleanly.
  A broken pipe inside a command still signals failure.
- Review scripts that replace files. Writers using `twat.common.files` check
  destinations before writing. Even with `overwrite=True`, an output cannot
  point to an input through a symlink or hard link.

### Migrating plugins

| Package | What to change |
| --- | --- |
| `twat-audio` | Import `resample_audio` and `AudioProcessConfig` from `twat_audio.operations`. Drop the `debug` argument, `generate_audio`, the old `twat_audio.twat_audio` module and the `parallel` extra. Built-in file commands print the output path and require `--overwrite` for replacements. Put child options after `--`. |
| `twat-cache` | Replace engine configuration, contexts, `bcache`, `mcache` and `fcache` with `@ucache` for memory or `@ucache(disk=True)` for disk. Use `get_cache_dir`, `set_cache_dir` and `clear_cache`. Disk keys now include the module and qualified function name. |
| `twat-coding` | Remove `--config-file` and the `fs` extra. Stub writers require explicit overwrite permission. `SmartStubGenerator` defaults to AST and mirrors paths from the inputs’ common parent. Check the exit status even if a batch wrote some stubs. |
| `twat-ez` | Use `py-needs` in place of the removed demo script. Spell out `--mode`. The host now dispatches the plugin CLI. |
| `twat-font` | Replace the template Click commands and `LegacyConfig` with the font tools and `Config`. Use the `woff2` extra for Brotli support. `convert` and `subset` infer the web format from the output extension and require `--overwrite` for replacements. Drop the `binary` and `fs` extras. |
| `twat-fs` | Install the `cache` extra for memoisation. Remove imports of `twat_fs.paths`. Use `--provider` and relative remote names. S3 and Dropbox require `--force` for replacement. Provider checks default to offline. An uncertain upload stops fallback, so check the destination before trying again. |
| `twat-genai` | Migrate from the 2.x `engines` and `core` APIs to `generate()`, `list_backends()`, `list_models()` and `query()`. Use the CLI verbs `generate`, `backends`, `models` and `query`, and `local` for on-device models. Export keys explicitly. Pass backend options as one JSON object in `--params` and choose the destination with `--output`. Read fal metadata from `MediaResult.raw` instead of sidecar files. Replace the retired fal models `canny`, `drct` and `ccsr`. Prompt expansion and seam repainting are opt-in. Collect a pending job by ID to avoid paying twice. |
| `twat-hatch` | Set generated projects’ `min_python` to at least 3.12. The `create` command now needs explicit permission to create a GitHub repository. Set `features.github_repo = true` to opt in. Repositories default to private. |
| `twat-image` | Change `image_alpha_utils` imports to `twat_image`. Retire the `imagealpha` script and `upload` extra. For `scale`, `crop`, `outcrop`, `normalize` and `convert`, pass inputs followed by `--output`. Supply crop coordinates with `--box`. Specify `--ratio 16:9` for the old outcrop canvas. Use top-level `generate` and `edit` with the `genai` extra. Pass `images` before `prompt` to `edit_image()`. Review previews before giving `dedup`, `sort` or `rename-match` the `--apply` flag. |
| `twat-labs` | Use the full `--verbose` option. Remove calls to the retired repository cleanup helper. |
| `twat-llm` | Drop the `fs` extra. Give `ask-batch` explicit overwrite permission for existing output. Failed calls no longer retry automatically. Only the bundled OpenAI models allow limited fallback. Check billing before repeating an uncertain request. |
| `twat-mcp` | Remove imports of `TwatMcpPlugin` and `mcp_search`. The entry point loads `twat_mcp` directly. It exposes `info` and `version` only. |
| `twat-mp` | Catch `WorkerError` in place of `WorkerException`. Use `--workers` and `--n` for benchmarks. Install the `aio` extra to use `AsyncMultiPool` and `apmap`. Handle `RuntimeError` when async tasks cannot be serialised or return a non-awaitable result. |
| `twat-os` | Declare any direct dependencies on Loguru, Rich, tomli or typing-extensions yourself. TOML paths now expand a leading tilde and missing sections inherit defaults. |
| `twat-search` | Replace short switches with `--engine` or `--engines` and `--num-results`. Pass arbitrary provider parameters via Python. Remove imports of `twat_search.paths`. Standalone Falla searches need both engine and query, and use `--use-async`. Direct engine failures exit 1 even in JSON mode. |
| `twat-speech` | Drop the `audio` extra and old provider imports. `transcribe` and `synthesize` use Audioflexy through `twat-audio`, accept a `tool` and return a `CompletedProcess`. Pass Speakup options after `--`. Give `repair-srt` explicit permission to replace a file. |
| `twat-task` | Install the `prefect` extra for workflows and remove the `parallel` extra. The example extraction task needs `overwrite=True` to replace a file. These sample tasks still produce no real audio or transcripts. |
| `twat-text` | Pass APS roots and models as one comma-separated value per option (`--root`, `--models`). Use `--overwrite` to replace published books or the semantic `current.json` pointer. Set `TWAT_TEXT_FREELLM_PATH` for the private bridge. |
| `twat-video` | Replace `import-audio` with `dub` and the old `genai` verb with `generate` or `animate` from the `genai` extra. Pass geometry to `crop-scale` instead of FFmpeg filters. Subtitle extraction writes a file per text track. Remove `--max-gap` and imports of `VideoClip`, `repair_srt_text` and `twat_video.operations`. Use `--overwrite` for replacements. |

### Host additions

- Use `twat.os` for the `twat-os` plugin. The host previously returned Python's
  own `os` module.
- Inspect registrations and installed distributions with `iter_plugins()`
  and `iter_available_plugins()` without importing plugins. Call `doctor()`
  to import each one and report failures.
- Plugin authors can use `run_cli` for typed arguments and local help,
  `check_output` to check a destination and `atomic_output` to stage a write.
  Replacements preserve file permissions and follow valid output symlinks.
- The release script checks the MCP package first, then the host and the
  remaining plugins in dependency order. It waits for the version to
  appear in PyPI’s JSON API and simple index before moving on.

## [1.7.6] - 2025-02-15

### Changed

- Updated dependencies in `pyproject.toml`
- Improved README.md documentation
- Refined package configuration

## [1.7.5] - 2025-02-15

### Added

- README.md documentation improvements
- Enhanced package initialization

### Changed

- Refactored `src/twat/__init__.py`
- Updated path handling in `src/twat/paths.py`
- Adjusted package dependencies

## [1.7.0] - 2025-02-13

### Added

- New .gitignore patterns

### Changed

- Restructured project layout
- Streamlined development workflow

## [1.6.2] - 2025-02-06

### Added

- Extended `pyproject.toml` configuration
- Added package metadata
- Improved dependency definitions

## [1.6.1] - 2025-02-06

### Changed

- Refactored initialization code in `src/__init__.py` and `src/twat/__init__.py`
- Improved path resolution in `src/twat/paths.py`
- Expanded test coverage

### Fixed

- Path resolution errors
- Initialization bugs

## [1.6.0] - 2025-02-06

### Added

- GitHub repository setup
- Plugin system implementation
- PEP 621-compliant packaging

### Changed

- Updated documentation
- Refined package structure

## [1.1.0] - 2025-02-03

### Added

- Core functionality in `src/__init__.py`
- Initial test suite in `tests/test_package.py`
- Enhanced `pyproject.toml` configuration

### Changed

- Improved .gitignore settings
- Updated README with additional details

## [1.0.1] - 2025-02-03

### Fixed

- `pyproject.toml` configuration issues
- Repository ignore patterns

## [1.0.0] - 2025-02-03

### Added

- Initial release
- Basic package structure
- Core module
- Package initialization logic
- Version management

[1.0.0]: https://github.com/twardoch/twat/releases/tag/v1.0.0
[1.0.1]: https://github.com/twardoch/twat/compare/v1.0.0...v1.0.1
[1.1.0]: https://github.com/twardoch/twat/compare/v1.0.1...v1.1.0
[1.6.0]: https://github.com/twardoch/twat/compare/v1.1.0...v1.6.0
[1.6.1]: https://github.com/twardoch/twat/compare/v1.6.0...v1.6.1
[1.6.2]: https://github.com/twardoch/twat/compare/v1.6.1...v1.6.2
[1.7.0]: https://github.com/twardoch/twat/compare/v1.6.2...v1.7.0
[1.7.5]: https://github.com/twardoch/twat/compare/v1.7.0...v1.7.5
[1.7.6]: https://github.com/twardoch/twat/compare/v1.7.5...v1.7.6
