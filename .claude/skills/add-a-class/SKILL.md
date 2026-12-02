---
name: add-a-class
description: Add a new C++ class, property, method or signal to this GDExtension and expose it to Godot, with its test and docs. Use when asked to create a node, resource, or any new engine-visible type or member.
---

# Add a class (or a member) to the extension

1. **Check the Godot API you will build on** (never guess a godot-cpp name):
   `python setup.py api <BaseClass>` (add `--filter <text>`, `--inherited`), or
   `python setup.py api --search <name>`.
2. **Generate the class:** `python setup.py new-class <Name> --base <GodotClass>`.
   It writes `src/<name>.hpp/.cpp` (validated example property, `_notification`
   for Nodes), registers it in `src/register_types.cpp`, writes
   `test_project/tests/test_<name>.gd` and lists it in `test_project/tests/README.md`.
   Undo with `--remove`. Preview with `--dry-run`.
3. **Build and test:** `python setup.py build-debug`, then
   `python setup.py test --suite test_<name>` -> `ALL 1 TEST FILES PASSED`.
4. **Grow it** using the cheat sheet in AGENTS.md §5.2 (bind every argument name,
   ADD_PROPERTY after its binds, hints that match the setter, `enum X : int`,
   `notify_property_list_changed()` when visibility depends on a value).
   Rules from §5.3 that prevent crashes: object arguments are `const Variant &`
   read with `live_object<T>()`; re-check objects by id after a signal emit or any
   script call; setters refuse bad input with one exact error and keep the old value.
5. **Test every new member:** round trip, refusal with the exact text
   (`expect_error_sequence([...])`), and for Nodes behavior in the tree (`add()`,
   `await idle()`).
6. **Document:** `python setup.py docs`, write each description it lists, run it again
   until `Undocumented: 0`.
7. **Icon (optional):** `icons/<Name>.svg` (16x16), then `python setup.py update-icons`.
8. `python setup.py check` -> `check: ALL GATES GREEN`.
