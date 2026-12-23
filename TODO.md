---
this_file: TODO.md
---

# After 3.0.0

- [ ] Publish `twat-mcp` 3.0.0: add its trusted publisher on PyPI, then rerun the failed release job. Until then `twat[all]` installs 1.0.3, which fails on import. The other 18 plugins passed the clean-install check (registration, import and console help).
- [ ] Check on Windows: `atomic_output(overwrite=True)` with a read-only target may fail in `os.replace` and leave a `.twat-*` file; tests that create symlinks need Developer Mode. Neither has been run on Windows.
