# AGENTS.md: how to work on this GDExtension

Godot 4 GDExtension in C++ (godot-cpp), with a headless, leak-checked GUT test
harness and tools for every step (`python setup.py --help`). This file is for
AI agents and humans alike, and it is written to be followed mechanically:
every step names the command to run and the output that means "done". If you
cannot show that output, the step did not happen.

Every rule here exists because breaking it once shipped a bug (most were
found while building [BlastBullets2D](https://github.com/nikoladevelops/godot-blast-bullets-2d)
on this template, which has its own, longer AGENTS.md). Every fact was
verified by running it. If one turns out wrong, fix this file in the same change.

**Read §0, §1 and §2 before anything else.** Use the rest as a reference.
Claude Code also loads the skills in `.claude/skills/` (fix-a-bug, add-a-class,
check-the-godot-api, ship-a-release): short versions of §2, §4.2, §5 and §10.

| § | Topic | § | Topic |
|---|---|---|---|
| 0 | Golden rules | 8 | Memory: leaks, sanitizers, Valgrind |
| 1 | Commands | 9 | Fuzzing and extreme-value sweeps |
| 2 | The work loop + fix protocol (red → green) | 10 | Shipping: release builds, portability, web |
| 3 | Decision table | 11 | Godot facts (probed) |
| 4 | Playbooks | 12 | Rules for automated bug hunters |
| 5 | Writing C++ classes | 13 | Updating the template |
| 6 | Preprocessor defines | 14 | Never edit |
| 7 | Writing tests | 15 | Final report template |
|  |  | 16 | Working with an agent: prompts, file map, rules for weaker models |

## 0. Golden rules

1. **Never guess.** Read the code, probe the engine (`python setup.py probe`),
   run the test. "Godot does X" without probe output is a guess, even when
   you are sure. Cite `file:line` for every claim.
   **Never invent a godot-cpp name.** Before calling a Godot method, using a
   property, a signal, an enum or an include, look it up:
   `python setup.py api <Class> --filter <text>` (or `--search <text>`). It
   answers from the API of the Godot version this project builds against,
   with godot-cpp's C++ types. Not listed = it does not exist in this version.
2. **Red first.** A bug fix starts with a test that FAILS for the right
   reason: its assert message, not a script error. A fix you never saw red is
   not proven. Then the fix makes it green.
3. **Never weaken a test** to make it pass. Fix the code. If the test itself
   pins a behavior you believe is wrong, stop and ask the user.
4. **Build only through the tools** (`python setup.py build-debug`) and read
   the exit code. A failed build leaves the OLD library in place; the test
   runner then refuses to run ("src/ changed after the last successful
   build") until a build succeeds.
5. **Small steps.** One concern per change; build and test after each.
6. **Error and warning texts are API.** Keep them byte-identical unless the
   change is the point, then pin the new text in a test.
7. **A fix covers every sibling.** Search for the same shape (other branches,
   the twin setter, the copy in another class) and fix all of them.
8. **Finish green:** `python setup.py check` prints `check: ALL GATES GREEN`.
9. **Unfinished is a valid result; claiming it done is not.** Report what is
   open, with the output that shows it.

## 1. Commands

Every command runs without prompts (scripts, CI, agents). `python setup.py`
without a command opens the interactive menu. On Linux/macOS use `python3` if
`python` is not Python 3.

```sh
python setup.py doctor [--platform P|all]   # what is installed / missing, with the exact fix (SDKs, Emscripten...)
python setup.py versions [--godot 4.8]      # THE tool versions per Godot (Emscripten, NDK, JDK, GUT, Apple minimums)
python setup.py easy-setup           # fresh clone -> configured, built and tested (finds Godot, newest stable godot-cpp)
python setup.py api Node2D [--filter pos] [--inherited] | api --search mouse   # the real Godot API, godot-cpp types
python setup.py new-class Weapon --base Resource [--dry-run|--remove]           # class + registration + test suite
python setup.py build-debug          # debug library for this machine (editor + tests); exit 1 = failed
python setup.py build-release        # release library (LTO per config); prints whether Linux builds are portable
python setup.py build --platform web|android|windows|macos|linux|ios [--arch A] [--release] [--debug-symbols] [--threads yes|no]
python setup.py build-web            # debug web build; checks Emscripten matches your Godot (§10.3)
python setup.py test                 # every GUT suite, headless, leak-checked (--suite <x>, --full, --list, --changed-only, --report)
python setup.py self-test            # proves the harness reports green, failures, mismatches and leaks
python setup.py test-tools           # the template's own tool tests (python unittest, any OS)
python setup.py install-gut [--godot 4.5]  # the GUT release that runs on your Godot (tests refuse a mismatch with this command)
python setup.py editor-smoke         # @tool probes in a headless editor (--scene <x>)
python setup.py probe -c 'probe("price", ItemData.new().price)'   # ask the engine + your built plugin
python setup.py release-tests        # the suites against the release library (Linux, Windows)
python setup.py sanitize             # the suites under AddressSanitizer + UBSan (Linux, GCC; --sanitizer address|undefined)
python setup.py format [--check]     # clang-format src/ (.clang-format = Godot style)
python setup.py portability          # what only MSVC / Clang reject, caught on any OS
python setup.py docs [--check]       # build, regenerate doc_classes/, list undocumented, rebuild, verify in an editor
python setup.py check                # ALL local gates in order, stops at the first failure
python setup.py editor | run         # open test_project in the editor / run its main scene (prints the pid for a debugger)
python setup.py export-web | serve-web   # export test_project for the web and open it in the browser
python setup.py check-binary         # will a built Linux library run on other machines? (glibc, CPU level)
python setup.py rename <name> | update-icons | export | link-godot | sync | update-template
python setup.py editor-configs [--check]   # rewrite the VS Code / Zed / Rider buttons from tools/editor_configs.py
```

Menus can be scripted too: `printf '3\n7\n4\n\nq\nq\n' | GODOTPP_INTERACTIVE=1 python setup.py`
answers one prompt per line (that is how `tools/tests/test_menu_tools.py`
drives every menu entry). Prefer the commands above; they never prompt.

Godot for tests and tools: `$GODOT_BIN`, else the path selected in the menu
(`tools/config.json` `godotActivePath`), else `godot` on PATH. On Windows use
the `*_console.exe` build. Tests always run in `test_project/` with the
library the last build installed in `test_project/addons/<plugin>/`.

## 2. The work loop

Do these in order for EVERY change. The expected output is shown.

1. **Understand.** Find the code (`rg -n name src/`), read the whole function
   and its callers, find the tests that pin it (`rg -n name test_project/tests`),
   note every error text it prints.
2. **Probe what you are unsure about.** Write the snippet to a file and run
   `python setup.py probe snippet.gd`. It runs as the body of an
   `ExtensionTest` test (`add()`, `await idle()`, `await physics()` work);
   `probe(label, value)` prints one line, flushed at once (a hang still shows
   how far it got); the errors and warnings it caused are listed after it.
   To claim what Godot does, probe Godot's OWN API, never your reimplementation.
3. **Red.** Add the test to the suite of that area (or a new suite, §7.4).
   Run `python setup.py test --suite <file> --full`. It must FAIL, and the
   failure line must be the assert you wrote, e.g.
   `FAIL test_negative_price_is_refused...: expected errors [...], got []`.
   A `SCRIPT ERROR` or `CRASH` is not red: it is a broken test.
4. **Change the code**, in the smallest step. Then:
   ```sh
   python setup.py build-debug     # "Compilation finished successfully"
   python setup.py test --suite <file>   # "ALL n TEST FILES PASSED (... no leaks)"
   ```
5. **Mutation check:** break your fix on purpose (old value, `if (false && ...)`),
   rebuild, the test must fail again; restore, rebuild, green. A test you never
   saw fail proves nothing.
6. **Format:** `python setup.py format`.
7. **Public API changed?** `python setup.py docs`, write every description it
   lists as undocumented (BBCode: `[method Class.name]`, `[member Class.name]`,
   `[param name]`), run it again: `Undocumented: 0` and `EDITOR SMOKE OK`.
8. **Everything:** `python setup.py check` -> `check: ALL GATES GREEN`.

### 2.1 The fix protocol (write these down before calling a fix done)

| # | Question | Evidence |
|---|---|---|
| E1 | Where does the expected behavior come from? | Godot's own output (probe), an existing test (`file:line`), `doc_classes/`. "Obviously right" is not a source. |
| E2 | Is it reachable through the public API? | A GDScript probe or test that triggers it. Not reachable: report it as latent, do not "fix" it. |
| E3 | Who else has the same shape? | The search you ran for siblings and the list it gave. Fix all, or name the open ones. |
| E4 | What pins the old behavior? | Search the tests for the function, the property and several fragments of every message you touch. A pin that disagrees: STOP and ask. |
| E5 | Who writes and reads every value you now cache? | Every bound property can be set from a script at any time. A stored snapshot goes stale. |
| E6 | What did a new guard or early return change? | A table: null, freed, empty, same value, out of tree, NaN/INF/huge — before and after. |

## 3. Decision table

| Situation | Do this | Never do this |
|---|---|---|
| A test fails after your change | Read the full failure (`--full`), reproduce with `--suite <file>`, fix the code | Edit the assertion to match the new behavior |
| `CRASH` / no JUnit report | The library failed to load or crashed: rebuild; read the output for `SCRIPT ERROR`, `class_db.cpp`, a signal | Assume it passed |
| "src/ changed after the last successful build" | The last build failed (or never ran): fix the compile error, rebuild | `--allow-stale` |
| `LEAK` verdict | Something survived: free nodes you `new()`ed outside the tree, free RIDs, disconnect | `--no-leaks` and call it green |
| Unexpected `push_error` fails a test | Find the emitter (`rg -n "<text>" src/`); is the test input or the code wrong? | Swallow the error |
| A warning must be pinned | `expect_warning_sequence([...])` | `expect_error_sequence` (it ignores warnings) |
| Unsure what Godot does | Probe it (§2 step 2) | Answer from memory |
| Godot crashes when loading the library | `nm -D -u -C <lib> \| grep -i <your namespace>` (a virtual declared but never defined); did a build for another platform run just before? (§11) | Rebuild blindly |
| The class reference shows old text | Rebuild, then Project > Reload Current Project (§11) | Hot reload and hope |
| Need to step through C++ | `python setup.py build --debug-symbols`, then a debugger (§4.7) | printf debugging for hours |
| You believe a value "never changes" | Search its setter: a bound property is script-writable any time | Remove the refresh that keeps it live |
| An existing test contradicts your fix | It pins a contract: ask the user | Edit the test |

## 4. Playbooks

### 4.1 Fix a bug (red -> green)
1. Reproduce through the public API: a probe snippet or a test.
2. Find the cause; cite `file:line`. Search for siblings (E3).
3. Answer E1, E4, E5, E6 BEFORE writing code. No source, or a pin that disagrees: ask.
4. Red test in the area's suite; run; it fails on your assert.
5. Smallest fix; build; green; full suite green; mutation check.
6. Report the E1-E6 row (§15).

### 4.2 Add a class
1. `python setup.py api <Base>` to see what you build on, then
   `python setup.py new-class <Name> --base <Base>`: it writes
   `src/<name>.hpp/.cpp` (§5 rules applied: a validated example property, a
   `_notification` for Nodes), registers the class in `src/register_types.cpp`,
   writes `test_project/tests/test_<name>.gd` and lists it in
   `test_project/tests/README.md`. `--dry-run` shows it; `--remove` undoes it.
   (A class that inherits another of YOURS: register it after its parent by hand.)
2. `python setup.py build-debug`, then `python setup.py test --suite test_<name>`
   -> `ALL 1 TEST FILES PASSED`. Verified: a generated Resource and a Node2D
   built and passed (17 tests, no leaks), `--remove` restored every file.
3. Replace the example property with yours; keep the test shape.
4. An icon: `icons/MyClass.svg` (16x16, named exactly like the class), then
   `python setup.py update-icons`.
5. `python setup.py docs`, write the descriptions, run it again.
6. `python setup.py check`.

### 4.3 Add a property or a method
Bind it (§5.2), validate it (reject + keep the old value + one exact error),
give it a hint that matches the setter, test the round trip AND the refusal
(the ClassDB sweep in `test_item_data.gd` covers new properties automatically),
document it.

### 4.4 Add a test suite
`test_project/tests/test_<area>.gd`, first line `extends ExtensionTest`, a
`##` paragraph saying what contract it pins, an entry in `tests/README.md`.
Run it and see one test FAIL once (put `assert_true(false)` in it, then remove
it): a suite that never failed may not be running.

### 4.5 Editor-only code (`@tool`, inspector plugins, previews)
The headless suites run with `Engine.is_editor_hint() == false`. Cover editor
paths with a probe in `test_project/tests/editor_smoke/` (copy
`item_data_probe.gd` and its scene): it runs inside a headless editor on a
throwaway copy of the project and prints `SMOKE OK`.

### 4.6 Build for another platform
First `python setup.py doctor --platform <p>`: it says what is missing and the
exact install command, and finds SDKs in their usual folders (an Android SDK
in `~/Android/Sdk` or emsdk in `~/emsdk` is used even when ANDROID_HOME / PATH
are not set). Then `python setup.py build --platform <p> [--arch <a>] [--release]`
(it refuses at once, with the fix, when a toolchain is missing). Toolchains:
Windows needs MSVC (or MinGW from Linux/macOS), macOS/iOS need Xcode on a Mac,
Android needs `ANDROID_HOME` + the NDK of the target Godot, web needs its Emscripten
(§10.3; both from `tools/godot_versions.py`, `python setup.py versions`). For every
platform at once, run the GitHub workflow `build-plugin.yml` (Actions tab >
"Build GDExtension Cross Platform Plugin" > Run workflow): it works in private
repositories too (they use your account's Actions minutes).

### 4.7 Debug a crash or step through C++
1. `python setup.py build --debug-symbols`.
2. `python setup.py link-godot` once (the editor configs start Godot from `.godot-bin/`).
3. VS Code: F5 > "Debug Godot Editor (Linux, gdb)" (or the macOS / Windows
   entry). Zed: F4 > "Debug Godot Editor". Rider: pick "Godot Editor" in the
   run configurations, press Debug. Each builds with debug symbols first.
   Any editor: `python setup.py run`, then attach to the printed pid.
   Terminal: `gdb -ex "break MyClass::method" -ex run --args .godot-bin/godot --path test_project`.
4. Verified: gdb stops at `src/item_data.cpp:12` in `ItemData::set_item_name`.

## 5. Writing C++ classes

### 5.1 Skeletons

A Resource with validated properties (the template's `src/item_data.*`):

```cpp
class Weapon : public Resource {
	GDCLASS(Weapon, Resource)
protected:
	static void _bind_methods();
public:
	void set_damage(int p_damage); // refuses < 0 with one error, keeps the old value
	int get_damage() const;
private:
	int damage = 1;
};
```

A Node that a game may script (`_ready` / `_process` in a script REPLACE the
extension's virtual of the same name, and GDScript cannot call `super` on it,
so do the work in `_notification`):

```cpp
class Turret : public Node2D {
	GDCLASS(Turret, Node2D)
protected:
	static void _bind_methods();
	void _notification(int p_what) {
		switch (p_what) {
			case NOTIFICATION_READY: set_process(true); break;
			case NOTIFICATION_PROCESS: tick(get_process_delta_time()); break;
		}
	}
private:
	void tick(double p_delta);
};
```

### 5.2 Binding cheat sheet

```cpp
void Weapon::_bind_methods() {
	ClassDB::bind_method(D_METHOD("set_damage", "damage"), &Weapon::set_damage);  // name EVERY argument
	ClassDB::bind_method(D_METHOD("get_damage"), &Weapon::get_damage);
	// ADD_PROPERTY AFTER both binds, or ClassDB silently drops it.
	ADD_PROPERTY(PropertyInfo(Variant::INT, "damage", PROPERTY_HINT_RANGE, "0,1000,1,or_greater"), "set_damage", "get_damage");
	ADD_GROUP("Timing", "timing_");          // properties named timing_* go in the group
	ADD_SIGNAL(MethodInfo("fired", PropertyInfo(Variant::OBJECT, "target")));
	BIND_ENUM_CONSTANT(MODE_SINGLE);         // with VARIANT_ENUM_CAST(Weapon::Mode) after the class
	ClassDB::bind_static_method("Weapon", D_METHOD("make_default"), &Weapon::make_default);
	GDVIRTUAL_BIND(_on_fire, "shots");       // a method scripts may override (see below)
}
```

A method a script can override: in the class `GDVIRTUAL1R(int, _on_fire, int)`
(`#include <godot_cpp/core/gdvirtual.gen.inc>`), bound with `GDVIRTUAL_BIND`
above, called with `int result = p_shots; GDVIRTUAL_CALL(_on_fire, p_shots, result);`
(`result` keeps your default when no script overrides it). Every line of this
section was compiled and probed: a script `extends Weapon` overriding
`_on_fire` returned its value, the refused `-1` kept the old damage, the enum
constant, the static method, the signal and the `Timing` group all worked.

- A property whose visibility depends on another (`_validate_property`): the
  setter of that other property calls `notify_property_list_changed()`.
- Script-bound enums: `enum Mode : int { ... }` (a fixed type: GDScript may pass
  any int, and an out-of-range value in an enum without one is undefined behavior).
- Emit with `emit_signal("fired", target)`; a handler may free anything (§5.3).
- Hints never offer what the setter refuses (`or_greater` / `or_less` when the
  setter accepts beyond the slider).

### 5.3 Rules that prevent real crashes

- **Never bind a typed `Node *` / `Object *` parameter, and never turn a
  script Variant into `Object *` with a cast.** A script may hand you a node
  it already freed; godot-cpp reads it through the dangling pointer before
  your code runs (probed: a typed `Node *` parameter received a non-null
  pointer to a freed node; the read happens in engine code, so even
  AddressSanitizer misses it). Bind `const Variant &` and use
  `live_object<T>()` (`src/live_object.hpp`): by instance id, null when freed.
- **User code may free anything:** a signal emit, `Object::call`/`get`, a
  `Ref<>` dropping to zero (a script's predelete), `instantiate()`,
  `add_child`, `set_visible`. After any of them, re-check every object by id
  (`ObjectDB::get_instance(id) == ptr`), `this` included. Never keep a pointer,
  reference or iterator into a container across them.
- **Bad input fails loud once and changes nothing:** "Weapon: damage must be
  >= 0, keeping the old value."
- **godot-cpp `Dictionary`: never move-assign into one** (`d = Dictionary();`,
  `d = make_dict();`): the old contents leak. Copy from an lvalue or `clear()`.
- **Never `std::make_shared`** (use `std::shared_ptr<T>(new T(...))`): its type
  tag is a GNU unique symbol; glibc then never unloads the library and every
  run reports Orphan StringName leaks. CI checks with `readelf --dyn-syms`.
- **Clamp floats before an int cast** (out-of-range casts are UB); read
  GDScript ints from Arrays as `int64_t`; a finite double above FLT_MAX is INF
  as `float`.
- **Every compiler:** no `, ##__VA_ARGS__` with empty args; include the header
  of every `std::` name you use; no narrowing in braces; non-ASCII text through
  `String::utf8()`. `python setup.py portability` checks it; CI builds with
  MSVC and Clang.
- **Hot paths:** no per-element allocation, no engine call per element where a
  hoisted one works; godot-cpp's `Vector2::dot()` / `length_squared()` are
  out-of-line calls: write component math in tight loops.
- **Memory:** `memnew` / `memdelete` for Objects; a Node you `memnew` and never
  add to the tree is yours to `memdelete` (or `queue_free` once in the tree);
  `Ref<T>` for RefCounted/Resource (never `memdelete` one).

## 6. Preprocessor defines (measured from this template's compile flags)

| Define | When | Use |
|---|---|---|
| `DEBUG_ENABLED` | `template_debug` and `editor` builds | extra checks and messages that cost time; gone from release games |
| `NDEBUG` | every build except `dev_build=yes` | disables `assert()` in third-party code |
| `TOOLS_ENABLED` | ONLY `target=editor` builds — the template's editor runs `template_debug`, so NOT defined there | editor-only code checks `Engine::get_singleton()->is_editor_hint()` at runtime, or registers its classes at `MODULE_INITIALIZATION_LEVEL_EDITOR` |
| `DEV_ENABLED` | `dev_build=yes` | engine-developer checks |
| `THREADS_ENABLED` | threaded builds (all but web `--threads no`) | code that needs threads |
| `HOT_RELOAD_ENABLED` | `use_hot_reload=yes` | — |
| `LINUX_ENABLED`, `WINDOWS_ENABLED`, `MACOS_ENABLED`, `ANDROID_ENABLED`, `IOS_ENABLED`, `WEB_ENABLED`, `UNIX_ENABLED` | the target platform | platform code |
| `REAL_T_IS_DOUBLE` | `precision=double` | `real_t` is `double` |
| `GDEXTENSION` | always | code shared with an engine module |

Measured: `python3 -c "import json; c=json.load(open('compile_commands.json')); print(sorted({f for f in c[-1]['command'].split() if f.startswith('-D')}))"`
after a debug build printed `DEBUG_ENABLED GDEXTENSION LINUX_ENABLED NDEBUG THREADS_ENABLED UNIX_ENABLED`.

## 7. Writing tests

### 7.1 The harness
- Every suite extends `ExtensionTest` (`tests/common/extension_test.gd`) and is
  listed in `tests/README.md` (the lint fails otherwise).
- Strict: any `push_error` or engine error the test did not claim fails it;
  `after_each` fails on a new orphan node or an unclaimed warning; the runner
  fails a file on a leak in Godot's exit report, a script error or a missing
  JUnit report (CRASH is never PASS).
- Time is simulated (`--fixed-fps 60`): every frame is exactly 1/60 s, as fast
  as the CPU allows. No wall-clock sleeps.

### 7.2 Asserting
- Pin errors RIGHT AFTER the call: `expect_error_sequence(["exact text"])`
  (count, order, wording); warnings: `expect_warning_sequence([...])`; silence:
  `expect_no_errors()` / `expect_warning_sequence([])`.
- Frames: `await idle(n)` (exactly n idle frames), `await physics(n)` (resumes
  INSIDE physics frame n). Never GUT's `wait_*_frames` (they resume after n+1).
- Prefer sweeps over examples: walk `ClassDB.class_get_property_list()` so new
  properties are covered automatically.
- `obj.set("misspelled", v)` silently does nothing: assert `"name" in obj`.
- A `Packed*Array` read out of an Array is a copy: write it back.
- Never name a helper like a GutTest internal (`_fail`, `_pass`): every
  failing assert of the file would pass. The lint rejects it.

### 7.3 Tests for the tools
`tools/tests/` (python `unittest`, no dependencies): `python setup.py test-tools`.
A change to a tool gets a test there; CI runs them on Linux, Windows and macOS
and on Python 3.10 (the oldest supported: never use newer syntax or APIs).

### 7.4 New suite template

```gdscript
extends ExtensionTest
## Weapon: damage round trips, a negative damage is refused with one exact
## error and keeps the old value.


func test_negative_damage_is_refused_and_keeps_the_old_value() -> void:
	var weapon := Weapon.new()
	weapon.damage = 5
	weapon.damage = -1
	expect_error_sequence(["Weapon: damage must be >= 0, keeping the old value."])
	assert_eq(weapon.damage, 5)
```

## 8. Memory: leaks, sanitizers, Valgrind

- **Leaks:** every test file runs with `--verbose`; Godot's exit report
  (`ObjectDB instances leaked`, `Leaked instance:`, `RID ... leaked`,
  `resources still in use`, `Orphan StringName`) makes the file red. The leak
  canary proves the detector works (`python setup.py self-test`). On macOS, `Orphan StringName`
  lines are not counted (§11).
- **Retention** (memory that grows without leaking at exit): count
  `Performance.get_monitor(Performance.OBJECT_COUNT)` over repeated identical
  cycles in a test; a count that keeps growing is the bug.
- **AddressSanitizer / UBSan** (`python setup.py sanitize`, Linux + GCC):
  rebuilds the library instrumented, swaps it in, runs the suites, ALWAYS puts
  the original back. Finds use-after-free, overflows, bad casts with
  `file:line`. A write into freed memory passes every assert: run it after any
  change to lifetimes, casts, enums or integer math.
- **Valgrind** (Linux): `valgrind --tool=memcheck --error-exitcode=1 godot --headless --path test_project --quit-after 300`.
  Build with `python setup.py build --debug-symbols` first. On distributions
  built for newer CPUs (CachyOS: x86-64-v3/v4) Valgrind dies with SIGILL in
  the loader: use a generic distro (a container) or the official Godot binary
  with a generic glibc; the plugin itself also carries AVX-512 from the static
  libstdc++ there, so build it with `use_static_cpp=no` for Valgrind runs.

## 9. Fuzzing and extreme-value sweeps

- **Sweep every knob at the extremes** in a probe and time it: NaN, INF, 1e30,
  1e9, 0, -1, huge counts. A freeze is a bug: `var t := Time.get_ticks_msec()`
  around the call, report anything above ~1 s for an input a game could pass.
- **A seeded fuzz suite** for systems with state: a loop of random operations
  (create, edit, free inside callbacks, re-enter the tree) from a fixed seed,
  checking invariants after every step (finite values, counts that add up, no
  errors). Print the seed on failure; read extra seeds from an environment
  variable (`OS.get_environment("FUZZ_SEEDS")`) for long soaks. Run soaks under
  `python setup.py sanitize --suite <fuzz>`.
- **Hostile scripts:** a fuzz step that frees the emitter inside a signal
  handler, or the target inside `_get`, finds the lifetime bugs (§5.3).

## 10. Shipping

### 10.1 Release builds
`python setup.py build-release` (+ `release-tests` on Linux/Windows: optimizer
bugs show up only there). `python setup.py export` zips `bin/` + manifest +
icons into `releases/<name>.zip`, always with `reloadable = false`.
The release workflow (`build-plugin.yml`) does the same on CI and runs
`tools/check_release_package.py addons/<name>` before zipping (every path the
manifest names present, `reloadable = false`, no `template_debug`, no build
leftovers; every binary is READ: architecture = its name, 64-bit Android 16 KB
pages, macOS universal, Apple `@rpath` install names, the macOS / iOS minimums
of the manifest's Godot (`tools/godot_versions.py` via `apple_min_versions`, also
passed to godot-cpp: without it a build needs the runner's macOS 26), iOS
`MinimumOSVersion`, web side modules). Linux arm32 cross compiles with
`arm-linux-gnueabihf-g++` (godot-cpp adds no arm32 flags: an arm64 runner built
arm64). The manifest sync into the target project never creates a missing
project folder (`tools/config.json` may hold a developer's machine path, which a
runner does not have); CI calls `set_reloadable(..., sync=False)`.

`python setup.py export-test-project` (CI: the same step after the package
check, artifact `test_project_unzip_me`) zips `test_project/` with the packaged
addon in `addons/<name>/`, README and LICENSE: anyone can open it in Godot and
try the plugin. It ships only git-tracked files, minus
`tools/test_project_zip_exclude.txt` (suites, GUT, ...), drops excluded editor
plugins from `project.godot` and FAILS when a shipped file names a `res://` path
the zip lacks (`tools/export_test_project.py`).

ONE version table: `tools/godot_versions.py` holds, per Godot minor version, the
Emscripten, Android NDK / SDK / build-tools, JDK, macOS / iOS minimums and GUT of
Godot's own official builds (sources in its docstring). Every tool reads it
(`required_emscripten`, `gut_for_godot`, `apple_min_versions`, doctor's and the
build's `ndk_version`), both workflows read it through `python tools/godot_versions.py
--github-output` (init-config's `versions` JSON), and `--readme` regenerates the
README table (a tool test fails when it is stale). A new Godot: add its row, never
a number in a workflow (a tool test rejects hard-coded Emscripten / NDK / JDK).

The SCons layer (`SConstruct`, `tools/scons_build_helpers.py`,
`tools/apple_helpers.py`, `tools/godot_versions.py`, `tools/check_release_package.py`,
`tools/export_test_project.py`, `tools/ci_build.py`) is the same file in this
template and in BlastBullets2D, and so is `.github/workflows/build-plugin.yml`:
fix both.

Runtime check in CI: EVERY build job runs the library it built
(`.github/scripts/check_build.py`), on every Godot version `godot_matrix.py` picks; it
cannot be turned off, and merge / release need every build job. It installs the official
editor (`install_godot.py`, the 32-bit one for x86_32) and the export templates of that
platform, puts the manifest + this `bin/` into a fresh project (`load_check.py
--from-build`, editor entries forced to the release library), exports exactly this
platform and architecture and runs the game: Linux x86_64 (also windowed under xvfb) /
x86_32 / arm64 / arm32 (qemu-user, `QEMU_LD_PREFIX`), Windows x86_64 / x86_32 / arm64 (built
natively on `windows-11-arm`), macOS (arm64, then the x86_64 slice through Rosetta), web
in headless Chromium, each Android ABI in an emulator (`--android-abi`; the x86_64 images
of API 31+ have no 32-bit ABIs, so arm32 and x86 use API 30), iOS built with xcodebuild.
Targets the editor cannot load (web, Android, iOS, arm32) use `--export-only`: the
export still packs the library, and the run is the check.

CI builds go through `tools/ci_build.py` (`build` in the release workflow, `run`
in the Tests workflow): the step prints a summary (progress, distinct warnings,
on failure the error lines and the last 40 lines), the whole output goes to
`build*.log`, uploaded as an artifact when the step fails. A broken link once
printed 255k lines (38 MB) into one step, which GitHub truncates. With
`SCONS_CACHE` set it adds `--cache-debug=-` (through `SCONSFLAGS`) and records
every cache file SCons read or wrote; after a green build the cache keeps only
those (`prune-cache`): SCons never deletes from a CacheDir, so a restored cache
grew by one build per commit. The release workflow saves the cache only on a
green build without an exact hit, then deletes the older caches of that target
and branch (one per target and branch); a rerun of the same commit restores it
whole and saves nothing.
`.github/workflows/retry-unstarted-jobs.yml` (same file in BlastBullets2D) re-runs a
failed Build or Tests run when EVERY failed job carries GitHub's "was not acquired by
Runner" annotation (no free macOS runner: 3 of ~8 runs on 2026-12-07), at most up to
attempt 3; a job that ran and failed is never retried. `workflow_dispatch` with a
`run_id` checks one run by hand. Facts behind it: config.json's `godotVersion` is the
one source of the API, the Apple minimums and (via the version menu) the
manifest's `compatibility_minimum` (SConstruct refuses the two disagreeing);
`threads` defaults to `yes` like godot-cpp (`no` builds godot-cpp without
`THREADS_ENABLED`: `Mutex` becomes a no-op on every platform, so only a
non-threaded web build passes `threads=no`); Apple framework assembly is
`NoCache` (a cache hit skipped the step that deletes the temp `.dylib`, which
then shipped) and a framework folder installs with `env.Install` (SCons has no
`InstallDir`). Compared with godotengine/godot-cpp-template (2026-11): it
builds Linux arm32 on an arm64 runner (an arm64 library), pins Emscripten
3.1.62 and ships bare `.dylib`s; this template cross compiles arm32, uses the
Emscripten of the target Godot's templates and ships signed-ready frameworks.

### 10.2 Linux portability (CachyOS and other optimized distributions)
A Linux library inherits the newest glibc symbols of the machine that linked
it, and godot-cpp links libstdc++ statically: on a distribution built for
newer CPUs that libstdc++ contains their instructions. Measured on CachyOS: a
library compiled with `-march=x86-64` carried 135 AVX-512 instructions and
needed glibc 2.38 — it crashes with "illegal instruction" on CPUs without
AVX-512 and refuses to load on Ubuntu 22.04/24.04. `python setup.py
check-binary` reports both; ship the Linux libraries the GitHub workflow builds
(Ubuntu 22.04: glibc 2.35, baseline x86-64; verified portable).

### 10.3 Web
The extension is a side module of Godot's web build: it must be built with the
SAME Emscripten as Godot's export templates (4.5: 4.0.10, 4.6–4.7: 4.0.20, 4.8: 6.0.12,
from godotengine/build-containers Dockerfile.web per branch; the `emscripten` column
of `tools/godot_versions.py`). `python setup.py build-web` checks
it; `export-web` adds a preset with GDExtension support ON (Godot's web exports
load no extension without it) and serves the export with the COOP/COEP headers
threads need (`serve-web`). Verified: the exported test project ran ItemData's
C++ in headless Firefox.

## 11. Godot facts (each probed; re-probe on a new Godot version)

| Fact | Notes |
|---|---|
| `area_entered` / `body_entered` arrive inside the physics query flush, before `_physics_process`; the server refuses `area_set_shape_disabled` / `area_set_monitorable` there | defer those writes |
| `call_deferred` from a physics callback still runs inside the physics frame, outside the query flush | |
| A 2D `NOTIFICATION_TRANSFORM_CHANGED` is deferred (not sent inside `set_global_transform`) | |
| In DEBUG builds Godot refuses `free()` on an emitting object; RELEASE builds delete it | test the release library |
| A body or area added to the tree is found by physics queries only after one physics step | |
| The headless renderer stores MultiMesh buffers, `get_instance_transform_2d()` returns identity, nothing is culled | |
| `.csv` files in the project are imported as translations | keep logs in a `.gdignore` folder |
| A hot reload at a fresh project's first editor launch corrupted the heap (5 of 20 launches) | `reloadable = false` by default |
| A rebuild that changes ONLY documentation is not shown by an open editor, even after a hot reload (probed on 4.7.2: a fresh launch shows the new text) | Project > Reload Current Project |
| godot-cpp generates its bindings into one folder sized for the target's pointer width and does not regenerate them when only that changes: a 64-bit build after a web build crashed Godot on load | `run_scons_build` passes `generate_bindings=yes` when the target changes |
| Threaded import aborts some first editor launches of a fresh clone | `test_project` imports single-threaded |
| GDScript `Vector2` is float32: `Vector2(1e30, 0).length_squared()` is INF | |
| `AtlasTexture.get_size()` with a fractional margin: 4.5 truncates region + margin as one sum, 4.6+ each part | ask Godot (`get_width()`), never re-derive its rule |
| 4.5 / 4.6 keep every instance shader parameter value a canvas item was given until the item is freed; 4.7 releases it | |
| From 4.8 the macOS editor ships per architecture, no universal zip | `.github/scripts/install_godot.py` handles both |
| A framework's `CFBundleIdentifier` may hold only A-Z a-z 0-9 - . : Xcode refuses an app whose framework says `com.gdextension.plugin_name` (Xcode 26.6, 2026-12-08) | `apple_bundle_identifier` turns every other character into `-` (Godot's own rule) |
| Godot's macOS export reads a framework's plist from `<framework>/Resources/Info.plist` only; elsewhere it warns and writes its own | `framework_plist_path`; the package check refuses a misplaced one |
| Godot exports every `[libraries]` path, then every `[dependencies]` path again (4.3 to 4.7): a plugin listed as its own dependency is in the iOS app twice | the manifest has no `[dependencies]`; the package check and `update-template` warn about a self-reference |
| Godot 4.7's iOS `libgodot.a` links only with the iOS 26 SDK (Xcode 26): Xcode 16 fails on `MTLTensorDomain` / `CADynamicRange*` | export iOS with Xcode 26 (GitHub runner `macos-26`) |
| GUT must match Godot (measured 2026-12-08 with suites + self-test): 9.5.0 runs on 4.5 only, 9.6.1 on 4.6-4.8, 9.7.1 on 4.7-4.8; GUT before 9.5 has no error tracking, so the harness needs Godot 4.5+ | `tools/gut_versions.py` holds the table; the runner refuses a mismatch with the `install-gut` command; CI installs the GUT per Godot |
| A typed `Node *` bound parameter receives a dangling pointer for a freed node (direct GDScript call) | §5.3 |
| On macOS every test file prints `Orphan StringName: <engine class> (static: 0, total: 2)` at exit, even an empty test: macOS often keeps a `dlclose()`d library loaded, so godot-cpp's cached class names outlive Godot's cleanup (godot-cpp#1848 shows the same lines) | the runner ignores those lines on macOS only (`leak_patterns`); objects, RIDs and resources are still leak-checked; `GODOTPP_STRICT_STRINGNAMES=1` checks them anyway |

## 12. Rules for automated bug hunters

- **Confirmed** = you ran it: the cause (`file:line`), a GDScript reproduction
  through the public API, the output you got, and the expected output with its
  source. **Suspected** = a static reading you could not reproduce: list it
  separately, never count it. **Refuted** = say how, in one line.
- Search the tests first: a behavior a test pins is a contract question, not a bug.
- Probe traps: `await physics(n)` resumes before later nodes processed that
  frame; a call that "did nothing" was usually refused loudly (read the ERROR
  lines); unseeded randomness makes runs differ; compare floats with a
  tolerance; a `SCRIPT ERROR` in your snippet is not a plugin crash.
- The real crashes are almost always one shape: a pointer, reference, iterator
  or index kept across a call that can run user code (§5.3). Prove one with
  `python setup.py sanitize` on a test that does it.

## 13. Updating the template

`python setup.py update-template` shows what a newer Godot++ changes;
`--apply` does it. A file is replaced only when your copy is exactly a version
the template once shipped (checked against the template's git history);
a file you edited gets the new version beside it as `<file>.template-new`.
Replaced files are backed up in `.template_backup/`. Your code, docs, icons,
tests, config and README are never touched. A project made before the updater
existed: `python <template checkout>/tools/update_template.py --project <your project>`.

## 14. Never edit

- `godot-cpp/` (a submodule: `setup.py` updates it), `test_project/addons/gut/`
  (vendored GUT, MIT; `python setup.py install-gut` swaps in the release for
  another Godot: `tools/gut_versions.py` holds the measured table).
- `SConstruct` options by hand (the tools set them through `tools/config.json`).
- `tools/config.local.json` (this computer's Godot paths: `godotActivePath`,
  `savedGodotPaths`; git-ignored, never in the committed `tools/config.json`).
- Never open the real `test_project` with a scene argument (headless or not):
  the editor saves that scene as open and reopens it next time.

## 15. Final report template

1. What changed, per area.
2. Each bug fixed: `E1 source | E2 reproduction | E3 siblings | E4 pins | E5/E6` and the test that pins it.
3. Verification: `check: ALL GATES GREEN` (or what failed), sanitizers when relevant.
4. Open questions for the user (contract changes you did NOT make).

## 16. Working with an agent

### 16.1 Prompts that work (for the person asking)

- **Bug:** "Fix: `<what happens>` when `<steps>`; expected `<what should happen>`.
  Follow AGENTS.md §2: show the failing test output, the passing output and
  `check: ALL GATES GREEN`."
- **Feature:** "Add `<class or property>` to `<class>`: `<behavior>`. Look the
  Godot API up with `python setup.py api`, use `new-class` for new classes,
  test the round trip and every refusal, document it with `python setup.py docs`."
- **Review:** "Review `<files>` against AGENTS.md §5.3 and §12. Report only what
  you reproduced with a probe or a test; list suspicions separately."
- **Release:** "Prepare a release (skill ship-a-release). Do not push."

Ask for the output, not for a summary of it: "paste the last line of
`python setup.py check`".

### 16.2 Where things are

| Path | What |
|---|---|
| `src/` | your C++ (`register_types.cpp` registers every class; `live_object.hpp` reads object arguments safely) |
| `doc_classes/` | the class reference XML (`python setup.py docs`) |
| `test_project/tests/` | GUT suites (`ExtensionTest`), listed in `tests/README.md`; `editor_smoke/` = editor-only probes |
| `test_project/tests_meta/` | the self-test canaries (never edit to make them pass) |
| `tools/` | every command (`python setup.py --help`); `tools/tests/` = their tests (`test-tools`) |
| `tools/config.json` | the project's settings (committed; no personal paths) |
| `.vscode/`, `.zed/`, `.run/` | editor buttons, GENERATED by `tools/editor_configs.py` (edit TASKS there) |
| `.claude/skills/` | Claude Code skills (short playbooks) |
| `godot-cpp/` | the submodule; `godot-cpp/gen/include/godot_cpp/` holds the generated headers after a build |

### 16.3 Rules for weaker models (each one was broken by a model once)

1. **One command, then read its whole output.** The first error line is the
   cause; later errors usually follow from it.
2. **Never claim a result you did not see.** "Tests pass" needs the
   `ALL n TEST FILES PASSED` line from THIS change; "builds" needs
   `Compilation finished successfully`.
3. **Never invent:** godot-cpp methods (`python setup.py api`), command flags
   (`python setup.py <command> --help`), file paths (`ls`, `rg --files`),
   Godot behavior (`python setup.py probe`).
4. **Never edit generated files:** `.vscode/tasks.json`, `.vscode/launch.json`,
   `.zed/*.json`, `.run/*.xml` (`python setup.py editor-configs` rewrites them),
   `godot-cpp/` (submodule), `test_project/addons/gut/`.
5. **A failing test is information, not an obstacle.** Fix the code; if the test
   is wrong, say why and ask.
6. **Stay in scope.** Change what was asked; list other problems you saw in the
   report instead of fixing them silently.
7. **Never commit, push, tag or delete branches** unless the user asked for
   exactly that.

