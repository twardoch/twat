---
this_file: TODO.md
---

# After 3.0.1

- [ ] `twat-video encode --compare` wrongly rejects clips cut without re-encoding that hold one frame for about two seconds or more. In `integrity.check_intact`, count the hidden packets when comparing with the declared length.
- [ ] `twat-genai`: a finished reply whose outputs carry job-like IDs is not saved; the error shows the ID or the links. Check against real provider replies before loosening the matching.
- [ ] Check on Windows: `atomic_output(overwrite=True)` with a read-only target may fail in `os.replace` and leave a `.twat-*` file; tests that create symlinks need Developer Mode. Neither has been run on Windows.
