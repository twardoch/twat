---
this_file: TODO.md
---

# After 3.0.0

- [ ] Publish `twat-mcp` 3.0.0: add its trusted publisher on PyPI, then rerun the failed release job. Until then `twat[all]` installs 1.0.3, which fails on import.
- [ ] Release 3.0.1 of the packages whose code changed since 3.0.0: `twat`, `twat-genai`, `twat-image`, `twat-llm`, `twat-mp`, `twat-video`. `twat-genai` is the urgent one: 3.0.0 can lose track of a paid job. Release `twat-video` before `twat-llm`.
- [ ] `twat-video encode --compare` wrongly rejects clips cut without re-encoding that hold one frame for about two seconds or more. In `integrity.check_intact`, count the hidden packets when comparing with the declared length.
- [ ] `twat-genai`: a finished reply whose outputs carry job-like IDs is not saved; the error shows the ID or the links. Check against real provider replies before loosening the matching.
- [ ] Check on Windows: `atomic_output(overwrite=True)` with a read-only target may fail in `os.replace` and leave a `.twat-*` file; tests that create symlinks need Developer Mode. Neither has been run on Windows.
