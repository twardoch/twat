---
this_file: WORK.md
---

# Host release preparation

The 3.0.0 host on `v3` covers 19 plugins. No release has been dispatched.
The release tests exercise the host publisher with fake Git, GitHub CLI
and PyPI responses under Bash 3.2.

- All 288 host tests passed on Python 3.12 and 3.14, including 23 release
  tests. Python 3.14 reported five Fire deprecation warnings.
- The sandbox blocked the uv cache lock for all three project checks.
  Used `python -m pytest` in installed Hatch environments with plugin
  autoload disabled. Installed Ruff passed lint and format checks.
  Mypy, ShellCheck and the Git whitespace check passed.
- Built and inspected a local wheel and source archive with the version
  set to 3.0.0. The wheel has one console script and 19 plugin requirements
  in `all`. Verified the plugin guide’s help examples offline.
- Before release, recheck GenAI, image and video commands and migration
  notes after the current edits. Verify sibling pins, then test all 20
  wheels together in a fresh environment. The controller handles release.
