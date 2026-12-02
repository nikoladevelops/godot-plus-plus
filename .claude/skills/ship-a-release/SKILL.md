---
name: ship-a-release
description: Prepare and verify a release of this GDExtension (all gates, release-library tests, sanitizers, portable Linux binaries, export zip, cross-platform CI build). Use when asked to release, publish, export, package or "make it ready to ship".
---

# Ship a release

1. `python setup.py check` -> `check: ALL GATES GREEN`.
2. `python setup.py release-tests` (Linux/Windows): the suites against the optimized
   library; optimizer-only bugs show up only here.
3. Linux: `python setup.py sanitize` (AddressSanitizer + UBSan). Any report is a bug.
4. `python setup.py docs --check` -> `Undocumented: 0`.
5. Binaries for every platform: push, then GitHub > Actions > "Build GDExtension Cross
   Platform Plugin" > Run workflow (works in private repositories too). Linux libraries
   built on this machine are NOT for shipping when `python setup.py check-binary` says
   NOT PORTABLE (optimized distributions such as CachyOS).
6. Local zip of what is built here: `python setup.py export --yes` -> `releases/<name>.zip`
   (always `reloadable = false`).
7. Report: the gates, the versions tested (`.github/workflows/tests.yml` matrix), anything
   left open. Never push, tag or publish without the user's explicit request.
