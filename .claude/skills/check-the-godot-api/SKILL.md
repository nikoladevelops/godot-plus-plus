---
name: check-the-godot-api
description: Look up the exact Godot / godot-cpp API (class, method, property, signal, enum, include path, C++ types) before writing or reviewing C++ that calls Godot. Use whenever unsure whether a Godot method exists, what it is called, its argument and return types, or which header to include.
---

# Check the Godot API instead of guessing

Godot's API changes between versions, and godot-cpp types differ from GDScript.
The template answers from the API file the build uses (your target Godot version):

```sh
python setup.py api Node2D                  # include, base classes, methods, properties, signals, enums
python setup.py api Node2D --filter rotation
python setup.py api Node2D --inherited      # plus everything it inherits
python setup.py api Vector2 --filter angle  # built-in types too
python setup.py api --search mouse          # every class, member and utility function by name
```

How to read the answer:
- Types are godot-cpp's: `float` -> `double`, `int` -> `int64_t`, RefCounted classes ->
  `Ref<T>`, other classes -> `T *`, typed arrays -> `TypedArray<T>`, enums -> `Class::Enum`.
  Parameters of class types are passed as `const T &` in the real headers.
- The first line is the `#include` to add.
- "not instantiable" = abstract or a singleton (`Class::get_singleton()`).
- Nothing found: the name does not exist in this Godot version. Do not invent it;
  search for the right one (`--search`) or ask.

Behavior (not just names) is checked by running it: `python setup.py probe -c 'probe("x", <expr>)'`.
The generated headers themselves are in `godot-cpp/gen/include/godot_cpp/` after a build.
