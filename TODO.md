---
this_file: TODO.md
---

# After 3.0.2

- [ ] `twat-genai`: a finished reply whose outputs carry job-like IDs is not saved; the error shows the ID or the links. Needs real provider replies, so paid runs: two attempts to loosen the matching without them lost jobs.
- [ ] `twat-video concat` and `merge-by-gap`: a gap colour other than black is slightly off when very irregular BT.709 clips are joined, because `drawbox` uses BT.601. Ordinary joins are right.
- [ ] `twat-video`: MXF output ends the picture where PCM sound ends, if the sound is shorter, because FFmpeg writes only complete blocks. Pad the sound or fail.
