---
this_file: issues/111-v3-plan.md
---

# twat v3.0.0 implementation plan

**Spec:** `issues/110.md` (binding). This plan argues from it.

**Goal:** port the `~/bin/img` media tools into `twat_image`, `twat_video` and `twat_genai`; reduce `twat_cache` to two backends; integrate `twat_audio` and `twat_speech` with vexy-audioflexy and vexy-speakup; clean up every repo; release all 20 packages as v3.0.0.

Paths: `HOST` = the `twat` repo root. `REPOS` = `HOST/plugins/repos`. Each plugin there is its own git repo, ignored by the host.

## Global Constraints

1. Backwards compatibility is waived. Consistency between twat packages is not: when an interface changes, its twat consumers change in this release.
2. `requires-python = ">=3.12"` in every package. Remove older-version classifiers and shims.
3. Work on branch `v3` in each repo. Never commit to `main`. Never push, tag or publish; the controller does that.
4. `/Users/adam/bin/img`, `github.vexyart/*` and everything else outside `HOST` are READ-ONLY sources.
5. Never run a tool that spends credits, submits a generation, downloads model weights, or uploads files. Tests are offline: mock HTTP and subprocess calls.
6. No secrets, account details, `/Users/...` or `/Volumes/...` paths in shipped code, tests or docs. Paths come from arguments, environment variables or platform directories.
7. `end-user tools` live in `twat_image` / `twat_video`. Non-AI code lives there too. All inference code, remote or local, lives in `twat_genai`. `twat_image` and `twat_video` never import a provider SDK.
8. `twat_genai` must not depend on `twat_image` or `twat_video`. They depend on it through a `genai` extra, imported lazily.
9. Importing a package, and `--help`, must work with only core dependencies installed. Heavy or platform-specific dependencies are optional extras, imported inside the function that needs them, with an error that names the extra.
10. CLIs use Fire. Keep each package's existing pattern: a dispatcher at `twat_X.__main__:main` plus `twat-x-<verb>` script entries.
11. No retry after a paid submission may have been accepted. Network reads and polls may retry at most 3 times.
12. Never overwrite an existing output file unless `overwrite=True`. Write downloads to a temporary file, then rename.
13. Cleanup uses `git rm` on tracked files only. Do not delete untracked files. `HOST/reference/bin-img-vid` is a symlink to live work: remove it with `git rm reference/bin-img-vid` and never with `rm -r`.
14. Every source file has a `this_file` comment. Type hints throughout. Files stay focused; aim for under 300 lines.
15. Tests run with `uvx hatch test`. A task finishes with zero failures and zero errors in its repo. Do not skip or delete a test to get there unless the feature it covers was removed; say so in the report.
16. Do not edit CHANGELOG version headings; add entries under `## [3.0.0]`.

## Shared interface: twat_genai backends

Defined in Task 4, consumed by Tasks 5, 6, 7, 9 and 11. Names and types are exact.

```python
# twat_genai/backends/base.py
Operation = Literal["t2i", "i2i", "t2v", "i2v"]
Route = Literal["api", "plan", "local"]

@dataclass(frozen=True)
class MediaRequest:
    operation: Operation
    prompt: str
    images: tuple[str, ...] = ()          # local paths or http(s) URLs
    model: str | None = None              # None = the backend's default
    output: Path | None = None            # file or directory; None = cwd, slug of prompt
    overwrite: bool = False
    dry_run: bool = False                 # validate and return the payload; no network write
    params: Mapping[str, Any] = field(default_factory=dict)  # backend-specific, passed through

@dataclass(frozen=True)
class MediaResult:
    backend: str
    operation: Operation
    files: tuple[Path, ...] = ()
    urls: tuple[str, ...] = ()
    job_id: str | None = None             # set when the job is still running
    raw: Mapping[str, Any] = field(default_factory=dict)

class BackendError(RuntimeError): ...     # every backend failure the user can act on

class Backend(ABC):
    name: ClassVar[str]
    route: ClassVar[Route]
    operations: ClassVar[frozenset[Operation]]
    def models(self) -> list[dict[str, Any]]: ...          # each dict has at least "id"
    def generate(self, request: MediaRequest) -> MediaResult: ...
    def query(self, job_id: str, *, output: Path | None = None,
              overwrite: bool = False) -> MediaResult: ...  # default raises BackendError

# twat_genai/backends/registry.py
def get_backend(name: str) -> Backend            # lazy import; unknown name -> BackendError listing names
def list_backends(operation: Operation | None = None) -> list[dict[str, Any]]  # name, route, operations; no backend import

# twat_genai/api.py, re-exported from twat_genai
def generate(operation, prompt, *, backend, images=(), model=None, output=None,
             overwrite=False, dry_run=False, **params) -> MediaResult
def list_models(backend: str) -> list[dict[str, Any]]
def query(backend: str, job_id: str, *, output: str | Path | None = None,
          overwrite: bool = False) -> MediaResult
```

`generate()` validates before any backend call: known operation, supported by the backend, non-empty prompt, and at least one image for `i2i`/`i2v`.

`query()` looks once. If the job is still running, it returns `job_id` and no files. If the job has finished, it saves the results under the same `output` and `overwrite` rules as `generate()` and returns `files`, plus any public `urls`. It never submits a job. `job_id` is self-contained: it holds everything needed to find the job, including the operation.

## Port map

"Merged" means one implementation takes the best behaviour of the listed scripts.

### AI scripts (`~/bin/img/ai`) → `twat_genai`

| Script | Target backend | Task |
| --- | --- | --- |
| `img_arliai`, `img_modelslab`, `img_pollinations`, `img_poe` | `arliai`, `modelslab`, `pollinations`, `poe` | 5 |
| `img_quotio_gpt`, `img_quotio_nano`, `img_quotio_grok` | `quotio-gpt`, `quotio-nano`, `quotio-grok` | 5 |
| `imgnanobanatrans`, `../img1inpaint` | features of `gemini` (two-image relight) and `openai` (`mask` param) | 5 |
| `_img_cli`, `img_service` | shared `backends/_mcp.py`; generic `service` CLI verbs | 6 |
| `img_higgsfield`, `img_kling`, `img_magnific`, `img_heygen` | same names | 6 |
| `img_pika`, `img_pika_api`, `img_pollo`, `img_pollo_cli`, `img_pixverse_cli` | `pika`, `pika-api`, `pollo`, `pollo-cli`, `pixverse` | 6 |
| `img_runway2` (current), `img_runway` (legacy) | `runway`; legacy not ported, superseded | 6 |
| `img_tobyflow` | `tobyflow` | 6 |
| `img_qwen_gguf`, `img_qwen_mlx`, `img_qwen_funacc`, `img_lens_mlx`, `img_bonsai_gguf`, `img_bonsai_mlx`, `img_zimage_ios`, `img_supra_onnx`, `img_anima_gguf`, `img_infinity_gguf` | `qwen-gguf`, `qwen-mlx`, `qwen-funacc`, `lens-mlx`, `bonsai-gguf`, `bonsai-mlx`, `zimage`, `supra-onnx`, `anima-gguf`, `infinity-gguf` | 7 |
| `img_qwen_pe`, `img_mindview` | runner-only tools (prompt enhancer; browser runtime), not backends | 7 |
| `img_tobyflow_sample`, `test_*`, `test-261103`, `*.sh` | not ported: experiments and live-spend checks; test ideas may be reused | – |
| `twat_genai_py` | is the `twat_genai` repo itself; exclude | – |

### Image scripts (`~/bin/img`) → `twat_image`

| Script | Target module | Notes |
| --- | --- | --- |
| `imgcrop`, `imgoutcrop`, `imgrecanvas`, `imgratio`, `imgborder.py`, `imgquart` | `geometry.py` | |
| `imgscale.py` | `scale.py` | Pillow engine in core; other engines behind extras |
| `imgdpi.py` | `dpi.py` | |
| `imggray2alpha`, `imgany2gray`, `imgalphafromdiff.py`, `imgontowhite` | `alpha.py`, existing `gray2alpha.py` | `imggray2alpha` merges into the existing module |
| `imgcolournormalize.py`, `imgrepalette`, `imgrepalette.py`, `imgnormalize.sh` | `color.py` | merged |
| `imgcolsep.py`, `imghalftone.py` | `printing.py` | |
| `scanify.py` | `scanify.py` | |
| `imgdedup`, `imgsort0/2/3/4`, `imgsortsimi`, `imgrenmatch` | `similarity.py` | the five sorters merge into one |
| `imgpngop.sh`, `imgpngop2.py`, `pngdoo.py` | `optimize.py` | external PNG tools, detected at run time |
| `imgrmbg2.py` | `background.py` | Apple Vision, `macos` extra |
| `img2layers/*`, `imgpsdlayers` | `psd.py` | `psd` extra; the three versions merge |
| `imgproxyproc/imgproxyproc.py` | `proxy.py` | downscale, process elsewhere, transfer back |
| `imagecolortransfer` | not ported | symlink into the huehoppy repo, which owns it |
| `imgpsdcollage`, `imgsvg2pngmono.sh`, `imgartdownloader.py`, `captcha*`, `img_lmsvision.py`, `img2llm`, `imgnanotrans.sh` | not ported | personal or hard-coded one-offs; not image tools; `img2llm` duplicates `twat_llm` |

### Video scripts (`~/bin/img`) → `twat_video`

| Script | Target module | Notes |
| --- | --- | --- |
| `vidcropscale.py`, `vidhwscale.py`, `vidhalfsharpen*.sh`, `vidmaskhalf.py`, `vidneg.py` | `transform.py` | merged into the existing crop/scale |
| `vidfps`, `vidfpsall.sh`, `vidframedrop.py`, `vidshortentoframes.py`, `vidinout.py`, `vidreverse`, `vid50` | `timing.py` | |
| `vidsplit.py`, `vid3split.py`, `vidglue`, `vidmergebygap.py`, `vidmergebygap1.py` | `editing.py` | |
| `viddub*.py`, `viddub.sh`, `vidimportaudio`, `vidpredub.py`, `vidreverb.py` | `audio.py` | one FFmpeg mux path; reverb behind an extra |
| `vidkenburns.py`, `vidgrainer.py`, `img2vid`, `vid2nbitapng.py` | `effects.py`, `frames.py` | |
| `vidframe.sh`, `vidstartendframe*.sh`, `vidren2jpgall` | `frames.py` | |
| `vidmp4to5.py`, `vidmp4to5my.sh`, `vidsqueeze.py`, `vidsqueeze.sh` | `encode.py` | one encoder with presets, not a line-by-line port |
| `mkv2srt.py`, `srtmultifix.py` | `subtitles.py` | |
| `vidrenmatch.py` | `similarity.py` | |
| `vidmenubar.py` | not ported | personal screen-recording crop |
| `vidnowatermark-sora.py` | not ported | removes a provider's AI-provenance watermark |

---

### Task 1: twat_cache — two backends

Repo: `REPOS/twat_cache`.

Backends: `cachetools` (memory) and `diskcache` (disk). Both had releases in December 2026 and no open PyPI advisories on 2026-12-23; `aiocache` and `klepto` are stale, and `cachebox`, `joblib` and `functools` duplicate these two.

Public API, exact:

```python
def ucache(func=None, *, ttl: float | None = None, maxsize: int | None = None,
           disk: bool = False, folder: str | Path | None = None,
           key: Callable[..., Hashable] | None = None)
def clear_cache(folder: str | Path | None = None) -> None   # None = every cache made in this process
def get_cache_dir() -> Path
def set_cache_dir(path: str | Path) -> None
__version__
```

- `ucache` works bare or with arguments, on sync and async functions. Async functions cache the awaited value, never the coroutine. Exceptions are not cached. Cached `None` is a hit.
- The wrapper has `cache_clear()` and `cache_info()` (hits, misses).
- Memory cache is thread-safe. `ttl` needs `TTLCache`; otherwise `LRUCache`. Default `maxsize` is 1024.
- Default directory: `TWAT_CACHE_DIR`, else `platformdirs.user_cache_dir("twat")/"cache"`.
- Disk keys include module and qualified name, so two functions sharing a folder never collide.
- CLI verbs: `version`, `info`, `clear`.
- Runtime dependencies are exactly `cachetools`, `diskcache`, `platformdirs`, `fire`. No `pydantic`, `loguru`, `joblib`. Keep an empty-equivalent `all` extra because the host references `twat-cache[all]`.
- Delete the engines, manager, context, config and type modules, their tests, `.specstory`, `REVIEW`, `CLEANUP.txt`, `REPO_CONTENT.txt`, `cleanup.py` and other tracked agent debris. Rewrite README and `src_docs` to match; README under 150 lines.
- Target: under 400 lines in `src`.

Tests: sync, async, bare and called decorator, ttl expiry, maxsize eviction, disk persistence across two decorator instances, no collision, cached `None`, exception not cached, thread safety, unhashable arguments, custom key, clear, environment override.

### Task 2: twat_fs — adopt the new cache API

Repo: `REPOS/twat_fs`. Depends on Task 1.

- Replace the `twat_cache.utils.get_cache_path` monkeypatch in `__init__.py` with nothing; the cache has its own directory setting.
- Simplify the `ucache` import wrapper in `upload_providers/core.py` to: import it, or a no-op decorator when absent. Declare `twat-cache` as an extra if it is not a dependency.
- Do not cache credentials to disk. `dropbox.py` keeps its 5-minute memory cache.
- Apply the per-repo sweep in Task 14.

### Task 3: twat_search — adopt the new cache API

Repo: `REPOS/twat_search`. Depends on Task 1.

- Remove the monkeypatch, the unused `ucache` imports and the commented-out decorators.
- Cache once, at `web/api.py:search_detailed` level if its arguments can be keyed safely with a custom `key`; the key must exclude API secrets. If that cannot be done cleanly, remove the dependency instead and say so.
- Drop the DummyCache setup from `tests/conftest.py`.
- Apply the per-repo sweep in Task 14.

### Task 4: twat_genai — core and backend contract

Repo: `REPOS/twat_genai`.

- Implement the shared interface above, exactly.
- Remove the `twat-image` dependency (nothing in `src` imports it). Keep `twat-os`/`twat-fs` only if imported.
- Expose the four existing engines (`fal`, `chutes`, `openai`, `gemini`) as registered backends. Remove what this supersedes: `ProviderName`, the per-medium request classes in `models.py`, and any duplicate facade. Keep FAL LoRA and prompt-expansion features reachable through `params`.
- Provide shared helpers in `backends/_io.py`: prompt text or prompt file, output path from slug, atomic download, data URI, `WxH` parsing, API key lookup from named environment variables (values never logged).
- CLI: `twat-genai generate OPERATION --prompt … --backend …`, `backends`, `models BACKEND`, `query BACKEND JOB_ID`, `version`. Remove the old `image`/`video`/`list-providers`/`list-models` verbs.
- Fix the 27 failing tests: port those covering kept behaviour, remove those covering removed code.
- Provider SDKs become extras: `fal`, `openai`, `gemini`, `local`; `all` includes them.

### Task 5: twat_genai — API backends

Repo: `REPOS/twat_genai`. Depends on Task 4.

Port the Task 5 rows of the AI table. Read each script first: it is the behavioural spec for endpoints, payloads, defaults, polling and response parsing. One module per backend under `backends/`; the three Quotio backends share `backends/_quotio.py`. Use `httpx` directly where the script only uses `openai` for simple requests. The Quotio base URL comes from an environment variable with a loopback default.

Tests per backend: payload construction for each operation, response parsing, missing key, HTTP error, dry run performs no request.

### Task 6: twat_genai — account and MCP CLI backends

Repo: `REPOS/twat_genai`. Depends on Task 5 (same repo).

Port the Task 6 rows. First extract the common base into `backends/_mcp.py`: executable discovery, `--list --json`, schema lookup, exact tool call, JSON parsing, submit once, job polling, download. `img_higgsfield` currently holds helpers that `_img_cli` imports; put those in the base. Each backend then supplies tool names, model mapping and argument mapping only.

- A missing executable raises `BackendError` naming it and how to sign in.
- `generate` returns `job_id` with no files if polling times out; it never resubmits.
- Add `twat-genai service SERVICE tools|schema|run` for `img_service`.
- Specialised verbs that do not fit the four operations (PixVerse `transition`, `extend`, `upscale`; HeyGen `avatars`, `voices`) are reached through `service` or `params`; do not add new abstractions for them.

### Task 7: twat_genai — local inference

Repo: `REPOS/twat_genai`. Depends on Task 6 (same repo).

The local scripts pin conflicting runtimes, so ship them as isolated runners: `src/twat_genai/runners/<name>.py`, each a PEP 723 script executed with `uv run --script`, as vexy-audioflexy does. One `LocalBackend` in `backends/local.py` maps `MediaRequest` to a runner command line.

- Shared code used by several runners goes in one helper module that runners can import from their own directory.
- Model root: `TWAT_GENAI_MODELS`, then `LMSTUDIO_MODELS`, then `platformdirs.user_data_dir("twat")/"models"`. No external-volume defaults.
- Runners never download on `generate`; missing weights raise an error naming the `download` command.
- CLI: `twat-genai local RUNNER models|download|prepare|serve|…` passes arguments through and preserves the exit status.
- `mindview` and `qwen-pe` are available through `local` only.
- Verify the wheel contains the runners.

### Task 8: twat_image — non-AI tools

Repo: `REPOS/twat_image`.

Implement the image table. For each module: pure functions on `PIL.Image.Image` or arrays, thin file-level functions, then Fire verbs. Read the source scripts for behaviour; do not copy their console output code, `sys.exit` calls or duplicate helpers.

- Core dependencies stay `fire`, `numpy`, `pillow`. Extras: `color`, `psd`, `macos`, `optimize`, `scale`, `all`.
- Batch verbs accept files or a folder. Destructive verbs (`dedup`, `rename-match`) default to a dry run and need `--apply`.
- Remove the `src/image_alpha_utils` alias package and its script `imagealpha`.
- Fix the 8 benchmark errors.
- Every verb has a test on small generated images that checks pixels, sizes or metadata, not just that it ran.

### Task 9: twat_image — generation CLI

Repo: `REPOS/twat_image`. Depends on Tasks 4 and 8.

- `twat-image generate --prompt … --backend … [--model … --output … --dry_run]` and `twat-image edit IMAGE… --prompt … --backend …` call `twat_genai.generate` with `t2i` / `i2i`.
- `twat-image backends` and `twat-image models BACKEND` list only image-capable backends.
- Default backend from `TWAT_IMAGE_BACKEND`, else `gemini`.
- `genai` extra: `twat-genai[all]`. Unknown keyword arguments pass through as `params`.
- Until release, tests use the local `twat_genai` checkout; do not commit a path dependency.

### Task 10: twat_video — non-AI tools

Repo: `REPOS/twat_video`.

Implement the video table on the existing `ffmpeg.py` command layer. All FFmpeg calls are argument lists, never shell strings. Command construction is pure and unit-tested; a small set of integration tests renders one-second synthetic clips when FFmpeg is present and checks duration, dimensions and streams with ffprobe.

- Core dependencies: `fire`. Extras: `reverb`, `similarity`, `genai`, `image`, `all`. The current `all` lists developer tools; replace it. TODO.md claims an `image` extra that does not exist; add it.
- Delete `test_font_*`, `test_integration.py` stubs and any remaining font-organizer material.
- `vidsqueeze.py` is 2,588 lines: port target size, codec, CRF and audio options through presets, nothing else.

### Task 11: twat_video — generation CLI

Repo: `REPOS/twat_video`. Depends on Tasks 4 and 10.

As Task 9 for `t2v` / `i2v`: verbs `generate` (text) and `animate IMAGE`, plus `backends`, `models`, `query BACKEND JOB_ID`. Default backend from `TWAT_VIDEO_BACKEND`; with none set, exit with the list of video backends.

### Task 12: twat_audio — audioflexy and speakup

Repo: `REPOS/twat_audio`.

vexy-audioflexy 1.1.x is not on PyPI, so it cannot be a declared dependency. vexy-speakup 1.0.4 is on PyPI, macOS only.

- `vexy.py`: `audioflexy(args) -> CompletedProcess` finds `vafx` on `PATH`, else runs `uvx --from git+https://github.com/vexyart/vexy-audioflexy vafx`; the result reports which. Preserve child arguments, order and exit status. `list_tools(namespace)` parses `vafx tools list`.
- Verbs: `fx TOOL …`, `separate …`, `detect …`, `tools [NAMESPACE]` through audioflexy; `restore INPUT …` through `vexy-speakup run`.
- `speakup` extra: `vexy-speakup>=1.0.4; sys_platform == "darwin"`.
- Remove `genai.py`: it calls a `generate_audio` that does not exist. Merge `twat_audio.py` and `operations.py` duplicates.
- Expose `run_audioflexy` publicly for Task 13.
- Check real argument names against the installed `vafx` and `vexy-speakup` with `--help` only.

### Task 13: twat_speech — audioflexy and speakup

Repo: `REPOS/twat_speech`. Depends on Task 12.

- `transcribe`, `synthesize`, `diarize` and `translate` run audioflexy's `asr`, `tts`, `diarize` and `translate` through `twat_audio`'s public function, with a `tool` argument to choose an adapter. Replace `providers.py`, which calls functions that do not exist.
- `restore` delegates to `twat_audio`.
- `twat-audio` becomes a core dependency. Keep subtitles and dub plans.
- Tests fake the executables and check the exact argument lists and exit-status propagation.

### Task 14: remaining plugins — sweep

Repos: `twat_coding`, `twat_ez`, `twat_font`, `twat_hatch`, `twat_labs`, `twat_llm`, `twat_mcp`, `twat_mp`, `twat_os`, `twat_task`, `twat_text`. One commit series per repo; may be dispatched as several batches.

Per-repo sweep, also applied inside every other task's repo:

- Python 3.12 floor; `ruff check` and `ruff format --check` clean on `src` and `tests`; remove dead code, unused dependencies and `sys.version` shims.
- `git rm` tracked agent debris: `.specstory`, `.cursor*`, `.sisyphus`, `.omc`, `CLEANUP.txt`, `REPO_CONTENT.txt`, `*.log`, `llms.txt`, duplicated agent instruction files (keep `AGENTS.md`), stale plans. Add ignore rules for them.
- Keep `LICENSE`, `README.md`, `CHANGELOG.md`, `pyproject.toml`, `build.sh`, `publish.sh`, `.github`, documentation sources and the built `docs` site.
- README matches the real CLI. `## [3.0.0]` changelog entry. TODO/PLAN list only open work.
- `twat.plugins` entry point, `[project.scripts]`, `__version__` and `all` extra are present and correct.
- `uv build` succeeds, and the wheel holds only the package.

Known failures to fix: `twat_coding` 13 failed; `twat_mp` 8 failed and 10 errors (missing async and benchmark plugins in the test environment); `twat_mcp` 2 collection errors; `twat_llm` as measured in the baseline.

### Task 15: host — cleanup

Repo: `HOST`. Depends on Tasks 1–14.

- `git rm` `reference/` (see constraint 13), `ruvector.db`, `.sisyphus`, `TLDR*.txt` and superseded issue files; keep `issues/110.md` and this plan. Trim `.gitignore` to rules that apply, keeping `plugins/repos/` and `private/`.
- Python floor, extras and docs to match the new packages. Extras for siblings pin `>=3.0.0`.
- `publish-all.sh TAG`: takes a required tag, releases in dependency order, waits for each PyPI version to appear, stops on first failure, never runs `git add`.
- Update README, `src_docs`, SPEC, PLAN, TODO, WORK, CHANGELOG.

### Task 16: integration gate

- In every repo, set sibling pins to `>=3.0.0`.
- Build all 20 wheels as version 3.0.0 locally (`SETUPTOOLS_SCM_PRETEND_VERSION` or equivalent), install them together in one clean Python 3.12 environment, run `twat --list`, every console script with `--help`, and each package's import.
- Scan every repo's `v3` diff and tree for secrets and constraint 6 paths.
- Record results in `WORK.md`.

### Task 17: release (controller only)

- Resolve the two PyPI trusted-publisher failures seen on 2026-12-14 (`twat-coding`, `twat-mcp`) before tagging anything. That is an account setting on pypi.org and needs the owner.
- Merge `v3` into `main` in each repo, push, then release v3.0.0 in dependency order.
- Verify each GitHub run, tag SHA and PyPI version.
