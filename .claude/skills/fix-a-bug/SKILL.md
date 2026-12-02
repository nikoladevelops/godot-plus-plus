---
name: fix-a-bug
description: Fix a bug in this GDExtension the proven way (red test, fix, green test, mutation check). Use for any bug report, crash, wrong value, unexpected error text or failing test in the C++ plugin or its tools.
---

# Fix a bug: red -> green, with proof

Follow AGENTS.md §2 and §2.1. Every step ends in output you can paste; no output, not done.

1. **Reproduce through the public API.** Write a probe (`snippet.gd`, the body of an
   ExtensionTest test) and run `python setup.py probe snippet.gd`. Read every line it
   prints, including the errors and warnings listed after the probe output.
2. **Find the cause** with `rg -n "<name or error text>" src/`. Read the whole
   function and its callers. Write down `file:line`.
3. **Answer E1-E6** (AGENTS.md §2.1). E1: where does the expected behavior come from:
   Godot's own output (probe Godot's API, not the plugin's), an existing test, or
   `doc_classes/`. E4: `rg -n "<several fragments of the message>" test_project/tests`.
   A test that pins the old behavior means: STOP and ask the user.
4. **Red:** add a test to the area's suite in `test_project/tests/`, run
   `python setup.py test --suite <file> --full`. It must FAIL on your assert
   (not `SCRIPT ERROR`, not `CRASH`).
5. **Fix** the smallest thing. `python setup.py build-debug` must print
   `Compilation finished successfully`; then the suite: `ALL n TEST FILES PASSED`.
6. **Siblings (E3):** search for the same shape (other branches, the twin setter,
   the copy in another class). Fix all of them or name the ones left open.
7. **Mutation check:** break the fix on purpose, rebuild, the test fails; restore, rebuild, green.
8. **Finish:** `python setup.py format`, then `python setup.py check` must end with
   `check: ALL GATES GREEN`. Report the E1-E6 row (AGENTS.md §15).

Never: edit an assertion to match new behavior, swallow an error, skip the build check,
claim Godot behaves some way without probe output.
