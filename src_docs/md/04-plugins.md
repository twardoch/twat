<!-- this_file: src_docs/md/04-plugins.md -->

# The 19 plugins

Find the plugins installed in your environment, then ask one for help.
With `twat-image` installed, both spellings show the same crop options.

```bash
twat --available
twat image crop --help
twat-image crop --help
```

Each row names a separate Python distribution. The host uses the part after
`twat-` as the plugin name. For example, `twat-image` registers `image`,
which you can also access as `twat.image` in Python.

| Package | What it does | Try it |
| --- | --- | --- |
| `twat-audio` | Transcodes audio, normalises loudness and replaces soundtracks. Connects to Audioflexy and Speakup for extra processing. | `twat-audio normalize --help` |
| `twat-cache` | Caches function results in memory or on disk with `ucache`. The CLI inspects and clears disk caches. | `twat-cache info --help` |
| `twat-coding` | Extracts imports and generates compact Python stubs from a file or directory. | `twat-coding pystubnik generate --help` |
| `twat-ez` | Finds executables on an extended search path and downloads content from URLs. | `twat-ez py-needs --help` |
| `twat-font` | Reads font metadata, converts formats and subsets fonts by character, Unicode value or glyph. | `twat-font subset --help` |
| `twat-fs` | Uploads a file and returns a URL. It can try another provider if the first fails. | `twat-fs upload --help` |
| `twat-genai` | Lists generation backends and models, submits image and video requests and checks pending jobs. Also runs twelve local image tools, each in its own `uv` environment. | `twat-genai backends --help` |
| `twat-hatch` | Writes a project configuration and creates Python packages or plugins from it. | `twat-hatch create --help` |
| `twat-image` | Crops, scales, recolours and deduplicates images. Delegates AI generation and editing to `twat-genai`. | `twat-image crop --help` |
| `twat-labs` | Lists experiment modules and their descriptions. This release ships no experiments. | `twat-labs experiments --help` |
| `twat-llm` | Sends prompts to language models, runs batches and passes one response to the next prompt. Describes images and videos, and can name files after what they show. | `twat-llm ask-batch --help` |
| `twat-mcp` | Reports the package version and status. The `twat_mcp` module has no MCP server or client yet. | `twat-mcp info --help` |
| `twat-mp` | Maps Python functions over process or thread pools. The standalone CLI includes a benchmark. | `twat-mp bench --help` |
| `twat-os` | Shows system directories, reads the clipboard and opens files with their default applications. | `twat-os paths --help` |
| `twat-search` | Lists available search engines and runs web searches. | `twat-search list-engines --help` |
| `twat-speech` | Repairs SRT subtitles and plans dubbing. Uses `twat-audio` to run transcription, speech synthesis and speaker diarisation. | `twat-speech repair-srt --help` |
| `twat-task` | Reports package information. Its Python demo runs a Prefect flow with simulated audio and random transcript text. | `twat-task info --help` |
| `twat-text` | Cleans text, converts Markdown and HTML and estimates token counts. Uses `twat-llm` for summaries. | `twat-text clean --help` |
| `twat-video` | Splits, joins, dubs and encodes clips with FFmpeg, keeping every frame of clips with uneven timing. Delegates video generation and still-image animation to `twat-genai`. | `twat-video split-parts --help` |

For parallel processing, use the standalone `twat-mp` command to explore the
tools. The host command `twat mp` prints only the version.
