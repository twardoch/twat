---
this_file: PLAN.md
---

# After 3.0.0

## Verify the published packages

Install the published `twat[all]` in a fresh Python 3.12 environment.
Compare the 19 registrations with the [plugin guide](src_docs/md/04-plugins.md).
Check imports and console help without running providers. Record any
difference from the local wheel checks.

## Refresh the documentation site

Rebuild the site from the release sources with `src_docs/build.sh`.
Check the published navigation, the text example and all 19 plugin entries
against the installed packages.
