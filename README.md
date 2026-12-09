# Godot++: C++ GDExtension Template for Godot 4

[![Tests](https://github.com/nikoladevelops/godot-plus-plus/actions/workflows/tests.yml/badge.svg)](https://github.com/nikoladevelops/godot-plus-plus/actions/workflows/tests.yml)
[![Build](https://github.com/nikoladevelops/godot-plus-plus/actions/workflows/build-plugin.yml/badge.svg)](https://github.com/nikoladevelops/godot-plus-plus/actions/workflows/build-plugin.yml)
[![License: Unlicense](https://img.shields.io/badge/license-Unlicense-blue.svg)](LICENSE)

**Godot++** is a ready-to-use **Godot 4 GDExtension template** for writing **C++ plugins** with
**godot-cpp**. One command sets everything up, builds your plugin and runs its tests. Build for
**Windows, macOS, Linux, Android, iOS and Web** on your machine or with GitHub Actions. You also get a
headless **GUT test harness** with leak checks, **debugger buttons** for **VS Code, Zed and Rider**, and
instructions that let **AI coding agents** (Claude Code, Codex, Cursor, DeepSeek...) work on your
extension without guessing.

Stop fighting build systems: write C++, press a button, test it in Godot.

**Contents:** [Features](#features) · [Quick Start](#quick-start) · [Daily Loop](#your-daily-loop) ·
[Editor Buttons](#buttons-in-your-editor) · [Commands](#command-reference) ·
[Platforms](#compiling-for-every-platform) · [Debugging](#debugging-c) · [Testing](#testing-memory-and-crash-safety) ·
[Docs](#documentation-class-reference) · [AI Agents](#ai-coding-agents) · [Updating](#updating-the-template) ·
[Menu](#the-interactive-menu) · [Porting](#porting-an-existing-gdextension-plugin) · [Publishing](#publishing-your-plugin) ·
[Tips](#tips-and-pitfalls) · [Troubleshooting](#troubleshooting)

---

## Features

- **One-command setup:** `python setup.py easy-setup` checks your tools (and prints the exact install command
  for anything missing), pins godot-cpp to its newest stable release, finds your Godot editor, builds the
  plugin and runs its tests.
- **Every platform:** Windows, macOS, Linux, Android, iOS and Web, locally (`python setup.py build --platform ...`)
  or all at once with the included GitHub Actions workflow. `python setup.py doctor` tells you what each
  platform still needs and finds an Android SDK or emsdk that is installed but not set up.
- **Tested like a real product:** a headless, leak-checked GUT test harness with a self-test, an editor
  check, AddressSanitizer + UBSan runs, tests of the release library, a portability check that catches
  MSVC-only errors on any OS, and CI on Linux, Windows and macOS against several Godot versions.
- **Buttons in your editor:** build (debug, debug with debug symbols, release), test, and launch Godot under
  the debugger, in VS Code, Zed and Rider, all generated from one list.
- **No guessing the API:** `python setup.py api Node2D` shows the real Godot API of your target version with
  godot-cpp's C++ types and the `#include` to add; `python setup.py new-class` writes, registers and tests
  a new class the right way.
- **Agent ready:** every command runs without prompts and answers `--help`; `AGENTS.md` gives AI coding
  agents (and new contributors) the commands, the red -> green work loop, crash-prevention rules and Godot
  facts found the hard way; Claude Code gets ready-made skills.
- **Ship with confidence:** release builds with Link-Time Optimization, Linux builds checked for portability,
  a web export served with the headers it needs, and a zip ready for the Godot Asset Store.
- **Stays up to date:** `python setup.py update-template` brings the newest tooling into a project made from
  an older Godot++ without touching your code.

See it in a real plugin: [BlastBullets2D](https://github.com/nikoladevelops/godot-blast-bullets-2d), an
optimized bullet-hell plugin built on this template.

---

## Quick Start

New to GDExtension? Watch the beginner tutorial: https://www.youtube.com/watch?v=I79u5KNl34o

**1. Create your repository.** On GitHub, click the green **Use this template** button (not Clone) to get a
copy with a clean history, then clone your copy. Then make three files your own, because your releases ship
them:

| File | Is now | Ships in |
|---|---|---|
| `README.md` | this guide | the plugin zip and the test project zip |
| `LICENSE` | the template's license (the Unlicense) | the plugin zip: put your plugin's license here |
| `test_project/LICENSE` | MIT, `Copyright (c) 2026 Your Name` | the test project zip: put your name in it (or pick another license) |

The release workflow and `python setup.py export-test-project` warn while any of them is still the template's.

**2. Install the prerequisites** (one time):

**Windows** (PowerShell):
```powershell
winget install Python.Python.3.12
winget install Git.Git
winget install Microsoft.VisualStudio.2022.BuildTools
# In the Visual Studio Installer: add "Desktop development with C++" to the Build Tools.
python -m pip install scons
```

**macOS**:
```sh
xcode-select --install
brew install python scons git
```

**Linux**:
```sh
sudo apt install build-essential python3 scons git      # Debian / Ubuntu / Mint / Pop!_OS
sudo dnf install gcc-c++ python3 scons git              # Fedora
sudo pacman -S base-devel python scons git              # Arch / CachyOS / Manjaro
```

Python 3.10 or newer is needed. On Linux and macOS, type `python3` wherever this README says `python` if
`python` is not Python 3.

**3. Set up, build and test**, in your clone:
```sh
git submodule update --init --recursive
python setup.py doctor            # optional: what is installed, what is missing, how to get it
python setup.py rename my_plugin  # your plugin's name (lowercase, digits, underscores)
python setup.py easy-setup
```

When Easy Setup prints `Ready. Your extension builds and its tests pass.`, you are set. It uses the whole
Godot API (no build profile: no "class not found" surprises) and the newest API your Godot can load. Prefer
to choose every step yourself? Run `python setup.py` and pick `[c] Custom Setup Wizard`.

**Cloning a plugin that already exists** (yours on another computer, or a teammate's):
```sh
git clone --recursive https://github.com/<you>/<your-plugin>.git && cd <your-plugin>
python setup.py easy-setup
```
Do not rename it again. Easy Setup sees an existing plugin and keeps what its repository commits (the godot-cpp
version, the target Godot API, the build profile), so you build exactly what CI builds; it finds your Godot,
installs the GUT that runs on it, builds and tests. A Godot older than the plugin's target cannot load it:
Easy Setup says which Godot to install. To move the plugin to newer versions on purpose: `python setup.py
easy-setup --newest` (newest godot-cpp, the newest API your Godot loads), then commit the change; CI follows the
new target by itself.

Your Godot game does not have to live in this repository: `python setup.py` > `[1]` > **Select Godot Project
Folder** points the builds at any project on your disk, so only your C++ code needs to be on GitHub.

### Supporting Older Godot Versions

A plugin built against the Godot 4.N API loads in Godot 4.N and every newer Godot, never in an older one. Easy
Setup picks the newest API your Godot can load. To reach more users, target the oldest Godot you want to
support:

```sh
python setup.py target 4.5        # compatibility_minimum = "4.5", godot-cpp compiles the 4.5 API
python setup.py build-debug && python setup.py check
```

Your code then only sees the 4.5 API (a method added in 4.6 is a compile error, so nothing breaks at runtime
on 4.5). Commit the change: CI builds against that API and runs every build on the target's own Godot, the
newest stable and the newest beta or release candidate (**Run workflow** > *Runtime check Godot versions*
takes an exact list, such as `4.5.2-stable,4.6.3-stable,4.7.2-stable,4.8-rc3`). The tools of each Godot
(Emscripten, Android NDK, JDK, Apple minimums) follow the target by themselves: see
[Tool versions per Godot version](#tool-versions-per-godot-version).

---

## Your Daily Loop

1. Write C++ in `src/` (new class: `python setup.py new-class Weapon --base Resource`).
2. Build: `python setup.py build-debug`, or the **Build: Debug** button in your editor.
3. In the open Godot editor: **Project > Reload Current Project**. Hot reload is off by default: on a fresh
   project's first editor launch it corrupted the heap in 5 of 20 launches, and an open editor never refreshes
   the class reference after a docs-only rebuild.
4. Test: `python setup.py test`. Before you commit: `python setup.py check`.

---

## Buttons In Your Editor

Every button runs a `python setup.py` command, so an editor does exactly what the terminal does.
The three builds have the same names everywhere:

| Button | What it builds |
|---|---|
| **Build: Debug** | the debug library the Godot editor and the tests load |
| **Build: Debug With Debug Symbols (for debugging)** | the same, plus symbols so a debugger can stop on your C++ lines |
| **Build: Release** | the optimized library a game ships |

**VS Code** (install the extensions it recommends when you open the folder):
- **Ctrl+Shift+B**: pick a build from the three above (plus Web).
- **Terminal > Run Task**: every task (tests, all gates, docs, open the editor, run the game, web export, doctor).
- **F5** (Run and Debug): "Debug Godot Editor" or "Debug Godot Game" for your OS (gdb on Linux, CodeLLDB on
  macOS, the Visual Studio debugger on Windows). Each builds with debug symbols first, then starts Godot with
  your C++ under the debugger: breakpoints in `src/` stop. "Attach To Running Godot" attaches instead.
- IntelliSense comes from **clangd** (it reads `compile_commands.json`, written by every build; wait for its
  first indexing to finish). Microsoft's C/C++ extension is installed for its debuggers only: its
  IntelliSense is switched off in `.vscode/settings.json`, so the two never fight.

**Zed** has no toolbar buttons for tasks; it has a task picker and the debugger (clangd works out of the box):
- **Alt+Shift+T** (`task: spawn`): every task, the three builds first. **Alt+T** reruns the last one.
- **F4** (`debugger: start`): "Debug Godot Editor" or "Debug Godot Game" (CodeLLDB), built with debug symbols first.
- A key for a build: add to your Zed keymap (`zed: open keymap`):
  ```json
  { "context": "Workspace", "bindings": {
      "f7": ["task::Spawn", { "task_name": "Build: Debug" }],
      "shift-f7": ["task::Spawn", { "task_name": "Build: Release" }] } }
  ```

**Rider** (run configurations, top right):
- Pick **Build: Debug**, **Build: Release**, ... and press **Run** (the green arrow).
- Pick **Godot Editor** or **Godot Game**: **Run** starts Godot, **Debug** (Shift+F9; F5 in the Visual Studio
  keymap) starts it under Rider's native debugger. Both build with debug symbols first.
- Rider runs the build configurations with bash (Git Bash on Windows).

The debuggers start Godot from `.godot-bin/`: a link to the Godot you selected, made by Easy Setup, by
"Select Godot Engine Executable Path", or by `python setup.py link-godot` (gitignored, so no personal path is
ever committed). All these files are generated from one list in `tools/editor_configs.py`: add a task there and
run `python setup.py editor-configs`.

Any other editor works too: point it at `compile_commands.json`, or at these include folders:
`godot-cpp/gdextension/`, `godot-cpp/gen/include/`, `godot-cpp/include/`, `src/`.

---

## Command Reference

Every command runs without the menu and never waits for input (scripts, CI, AI agents). Every command answers
`--help` without doing anything.

| Command | What it does |
|---|---|
| `python setup.py doctor [--platform P\|all]` | What is installed and what is missing, with the exact install command for your OS; finds an Android SDK or emsdk in its usual folder even without ANDROID_HOME / PATH (and `build` then uses it). |
| `python setup.py easy-setup` | Fresh clone -> configured, built and tested (see [Quick Start](#quick-start)). |
| `python setup.py new-class Weapon --base Resource` | Writes `src/weapon.hpp/.cpp` (a validated example property, `_notification` for Nodes), registers it, adds its test suite. `--dry-run` previews, `--remove` undoes it. |
| `python setup.py api Node2D [--filter pos] [--inherited]` / `api --search mouse` | The real Godot API of your target version with godot-cpp's C++ types and the `#include` to add. |
| `python setup.py build-debug` | Debug library for this machine (the editor and the tests use it). Exit code 1 = the build failed. |
| `python setup.py build-release` | Release library a game ships (LTO per your setting); on Linux it also says whether other machines can run it. |
| `python setup.py build [--platform P] [--arch A] [--release] [--debug-symbols] [--threads yes\|no] [--lto M]` | Any platform and architecture (see [Compiling For Every Platform](#compiling-for-every-platform)). |
| `python setup.py build-web` | Debug web build; checks your Emscripten matches your Godot. |
| `python setup.py test` | Every GUT suite headless, each file in its own Godot process. A file fails on a failed assert, an unexpected error or warning, a leaked object/RID/resource, an orphan node or a script error. `--suite <name>`, `--full`, `--changed-only`, `--report`. |
| `python setup.py self-test` | Proves the harness still works: a canary that must pass, canaries for failures, error mismatches and leaks that must be caught. |
| `python setup.py test-tools` | The template's own tool tests (any OS). |
| `python setup.py load-check [--export <preset>]` | Proves Godot loads the plugin and can call it: a fresh project in the editor and as a game, optionally exported and run (`--browser` for the web). |
| `python setup.py install-templates linux web` | Installs Godot's export templates for some platforms only (a fraction of the 1.3 GB download). |
| `python setup.py install-gut [--godot 4.5]` | Installs the GUT release that runs on your Godot (the tests stop with this command when the installed one does not). |
| `python setup.py editor-smoke` | A throwaway copy of the test project in a headless editor runs the `@tool` probes in `test_project/tests/editor_smoke/` (editor-only code, and the class reference showing your docs). |
| `python setup.py probe -c 'probe("price", ItemData.new().price)'` | Ask the engine and your built plugin a question; prints the answer and every error it caused. |
| `python setup.py release-tests` | The suites against the release library (Linux, Windows): optimizer-only bugs show up here. |
| `python setup.py sanitize` | The suites under AddressSanitizer and UndefinedBehaviorSanitizer (Linux, GCC): use-after-free, overflows, bad casts, with file:line. |
| `python setup.py format [--check]` | clang-format the C++ in `src/` (Godot's style). |
| `python setup.py portability` | Catches, on any OS, the C++ only MSVC or Clang reject. |
| `python setup.py docs [--check]` | The class reference in one go: build, regenerate `doc_classes/*.xml`, list what is undocumented, rebuild, verify in an editor that Help shows it. |
| `python setup.py check` | Every local gate in order (tool tests, editor configs, format, portability, build, self-test, suites, editor smoke, load check); stops at the first failure. |
| `python setup.py target 4.5` | The oldest Godot your plugin supports (see [Supporting Older Godot Versions](#supporting-older-godot-versions)); no version: pick from a list. |
| `python setup.py editor` / `run` | Open `test_project` in the Godot editor / run its main scene; prints the pid for a debugger. |
| `python setup.py export-web` / `serve-web` | Export the test project for the web and open it in your browser (see [Web](#web)). |
| `python setup.py check-binary` | Will a built Linux library run on other people's machines? (glibc version, CPU level) |
| `python setup.py rename <name>` | Rename the plugin everywhere (manifest, entry symbol, addon folder, config). |
| `python setup.py update-icons` / `export` | Install `icons/*.svg` into the addon / zip the plugin into `releases/` (always `reloadable = false`). |
| `python setup.py link-godot` / `sync` | Link the selected Godot for the debuggers / copy the build into your extra project folders. |
| `python setup.py editor-configs [--check]` | Rewrites the VS Code / Zed / Rider buttons from `tools/editor_configs.py`. |
| `python setup.py update-template [--apply]` | Update the template's tools to the newest Godot++ (see [Updating The Template](#updating-the-template)). |

The tests find Godot through `$GODOT_BIN`, the path you selected in the menu, or `godot` on PATH (on Windows
use the `*_console.exe` build so output reaches the terminal). Optional tools, only for the commands that use
them: `clang-format` (`pip install clang-format`), GCC on Linux for `sanitize`, Emscripten for web builds,
`ruff` and `basedpyright` if you change the Python tools.

---

## Compiling For Every Platform

| Target | Command | Needs |
|---|---|---|
| This machine (debug / release) | `python setup.py build-debug` / `build-release` | the compiler from Quick Start |
| Windows x86_64 / x86_32 / arm64 | `python setup.py build --platform windows --arch x86_64` | MSVC on Windows (or MinGW-w64 from Linux/macOS; LTO needs MSVC) |
| Linux x86_64 / x86_32 / arm64 / arm32 | `python setup.py build --platform linux --arch x86_64` | GCC or Clang (32-bit: `gcc-multilib g++-multilib`) |
| macOS (universal) | `python setup.py build --platform macos` | Xcode on a Mac |
| iOS | `python setup.py build --platform ios` | Xcode on a Mac |
| Android arm64 / arm32 / x86_64 / x86_32 | `python setup.py build --platform android --arch arm64` | Android SDK + the NDK of your Godot ([table](#tool-versions-per-godot-version)) |
| Web (threads on / off) | `python setup.py build-web --threads yes` / `--threads no` | Emscripten matching your Godot (see [Web](#web)) |
| Every platform at once | GitHub > Actions > **Build GDExtension Cross Platform Plugin** > Run workflow | nothing local |

`python setup.py doctor --platform all` tells you which of these this machine can build and what to install
for the rest. A build for another platform stops at once, with the fix, when its toolchain is missing. Add
`--release` for a release build and `--debug-symbols` for a build a debugger can step through. Switching
between a web build and a desktop build in the same checkout is safe: the tools regenerate godot-cpp's
bindings when the target's pointer size changes.

GitHub Actions run in public repositories for free and in **private** repositories on your account's free
Actions minutes (macOS minutes count 10x).

> ⚠️ **Linux builds from CachyOS (and other distributions built for newer CPUs) do not run on normal
> systems.** godot-cpp links the C++ standard library statically, and those distributions ship one compiled
> for newer CPUs. Measured on CachyOS: a plugin compiled for baseline x86-64 still carried 135 AVX-512
> instructions and needed glibc 2.38, so it crashes with "illegal instruction" on CPUs without AVX-512 and
> refuses to load on Ubuntu 22.04/24.04. Run `python setup.py check-binary` (release builds and exports run it
> for you) and ship the Linux libraries the GitHub workflow builds (Ubuntu 22.04, glibc 2.35, baseline
> x86-64: verified portable). Your local build is fine for your own testing.

### Tool versions per Godot version

Your plugin is built and tested with the tools Godot's own official builds use for the Godot version you
target (`godotVersion` in `tools/config.json`). This table lives in ONE place, `tools/godot_versions.py`
(with where each number comes from); every build tool, `doctor`, the tests and both CI workflows read it, so
changing your target Godot changes all of them at once. `python setup.py versions` prints it with your target
marked.

<!-- godot-versions:start (generated: python setup.py versions --readme) -->
| Godot | Emscripten (web) | Android NDK | Android SDK (target / min) | Build-tools | JDK | macOS min | iOS min | GUT (tests) |
|---|---|---|---|---|---|---|---|---|
| 4.5 | 4.0.10 | r28b (28.1.13356709) | 35 / 24 | 35.0.1 | 17 | 10.13 | 12.0 | 9.5.0 |
| 4.6 | 4.0.20 | r29 (29.0.14206865) | 36 / 24 | 36.1.0 | 17 | 10.13 | 14.0 | 9.6.1 |
| 4.7 | 4.0.20 | r29 (29.0.14206865) | 36 / 24 | 36.1.0 | 17 | 10.13 | 14.0 | 9.7.1 |
| 4.8 | 6.0.12 | r29 (29.0.14206865) | 36 / 24 | 36.1.0 | 17 | 11.0 | 15.0 | 9.7.1 |
<!-- godot-versions:end -->

- **Emscripten** must match exactly (see [Web](#web)); a Godot newer than the table has no known version.
- **Android NDK**: `python setup.py build --platform android` builds with it (`sdkmanager --install "ndk;<version>"`).
- **JDK** is what Godot's Android export (Gradle) needs; **macOS / iOS min** are written into the Apple builds.
- **GUT**: the release the tests install (`python setup.py install-gut`).

### Web

A web plugin is a side module of Godot's web build, so it must be built with the **same Emscripten version**
as Godot's web export templates (the Emscripten column [above](#tool-versions-per-godot-version)).

```sh
git clone https://github.com/emscripten-core/emsdk.git ~/emsdk && cd ~/emsdk
./emsdk install 4.0.20 && ./emsdk activate 4.0.20   # the version for your Godot (python setup.py versions)
cd <your project> && python setup.py build-web     # finds ~/emsdk by itself, or: source ~/emsdk/emsdk_env.sh
python setup.py export-web                          # exports test_project and opens it in your browser
```

`build-web` refuses a mismatched Emscripten and says which one to install; the CI workflows use the same table
(`tools/godot_versions.py`). `export-web` builds the `.wasm` it needs, adds a web export preset with **GDExtension
support on** (Godot's web exports load no extension without it), exports, and serves the game with the headers
threaded web exports need (a plain `python -m http.server` sends neither, so threaded exports stop at a blank
page). Godot's web export templates must be installed (Editor > Manage Export Templates).

---

## Debugging C++

1. `python setup.py build --debug-symbols` (or the **Build: Debug With Debug Symbols** button).
2. Start Godot under your debugger: the F5 / F4 / Debug buttons above, any debugger attached to the pid
   `python setup.py run` prints, or a terminal:
   `gdb -ex "break ItemData::set_item_name" -ex run --args .godot-bin/godot --path test_project`
3. Breakpoints in `src/` stop with full source and arguments.

---

## Testing, Memory And Crash Safety

- **Your tests** live in `test_project/tests/` (start from `test_item_data.gd`, the example class's suite) and
  extend `ExtensionTest`: a GUT base class with exact error and warning assertions
  (`expect_error_sequence([...])`) and an orphan and unclaimed-warning check after every test. GUT is
  vendored in `test_project/addons/gut/` (MIT).
- **Testing on another Godot version:** each GUT release runs only on some Godot versions (GUT 9.7 on 4.7+,
  9.6 on 4.6 to 4.8, 9.5 on 4.5). Testing with a Godot the installed GUT does not run on stops with the fix:
  `python setup.py install-gut` (the GUT for your Godot; `--godot 4.5` for another one). Easy Setup does it for
  you. The tests need Godot 4.5 or newer; a plugin that targets an older Godot is tested on 4.5+.
- **Editor-only code** gets a probe in `test_project/tests/editor_smoke/`.
- **Does Godot really load it?** `python setup.py load-check` copies a fresh, empty Godot project
  (`tools/runtime_check/`) with your built plugin, opens it in a headless Godot editor and runs its scene,
  which calls the plugin and prints `Plugin successfully loaded on <OS>, <arch>, Godot <version>: <plugin>`.
  It fails on a missing line, any error or warning, a crash or leaked objects. `--export Linux` (or `Web`,
  `Android`, ... with `--browser` for the web and a connected device or emulator for Android) exports that
  project with Godot's export templates and runs the exported game too; `python setup.py install-templates
  linux web` installs only the templates you need. The line comes from the load check class in
  `src/register_types.cpp`: **keep it** (it is internal, never shown in the editor, and costs nothing).
- **Leaks:** every test file runs with Godot's exit leak report; a leaked object, RID or resource fails the file.
- **Memory errors:** `python setup.py sanitize` runs the suites under AddressSanitizer and UBSan (Linux + GCC)
  and reports use-after-free, overflows and bad casts with file and line. Valgrind and fuzzing instructions are
  in `AGENTS.md` (§8, §9).
- **CI** (`.github/workflows/tests.yml`, every push): Python lint and strict types, the test lint and the C++
  format check; the tool tests on Linux, Windows and macOS (and Python 3.10); the plugin built and tested on
  Linux (GCC), Windows (MSVC) and macOS (Clang) on the Godot versions your target calls for, picked on every
  run: the newest release of your target version, the newest stable Godot and the newest beta or release
  candidate (a new Godot joins the day it is out; **Run workflow** takes an exact list too), each with the load
  check; web builds; portability, GNU-unique-symbol, editor smoke and release-library checks on Linux;
  sanitizers weekly.
- **The runtime check** (`build-plugin.yml`, in every build job, always on): the library the job just built goes
  into the fresh project, which is exported for exactly that platform and architecture and **run**, on each of
  those Godot versions: Linux x86_64 (also in a window with real rendering), x86_32, arm64 and arm32 (under
  qemu), Windows x86_64, x86_32 and arm64, macOS (Apple Silicon, and Intel through Rosetta), the web build in
  headless Chromium (threaded and not), every Android architecture in an emulator, and the iOS export compiled
  with Xcode. A library that fails to load fails its own build job, with the game's output in the log, and no
  zip is merged and no release is made.

---

## Documentation (Class Reference)

`python setup.py docs` builds, regenerates `doc_classes/*.xml` (your descriptions are kept, new members are
added empty), lists everything still undocumented, rebuilds (the docs are compiled into the plugin) and opens a
headless editor to check that Help shows every class description. An editor that is already open keeps the
class reference it loaded: use **Project > Reload Current Project**. Write descriptions in the XML with BBCode
(`[method ItemData.print_node_name]`, `[member ItemData.price]`, `[param node]`).

---

## AI Coding Agents

`AGENTS.md` (also read by Claude Code through `CLAUDE.md`) is written so that any coding agent, strong or weak,
can follow it mechanically: the commands, the red -> green work loop with the exact output that means "done",
a fix protocol, a decision table, playbooks (add a class, a property, a test, an editor probe, a platform),
compiled-and-probed C++ binding snippets, the preprocessor defines, crash-prevention rules, memory and fuzzing
recipes, Godot facts found the hard way, rules for automated bug hunters, and rules for weaker models (never
claim an unseen result, never invent an API or a flag).

What keeps an agent from guessing:
- `python setup.py api <Class>` answers what exists in YOUR Godot version, with godot-cpp's C++ types
  (checked against godot-cpp's generated headers).
- `python setup.py new-class` writes a class the right way the first time.
- `python setup.py probe` asks the engine; `python setup.py check` is the one "am I done" answer.
- Every command answers `--help` without doing anything, and none ever waits for input.

Claude Code also gets skills in `.claude/skills/`: **fix-a-bug**, **add-a-class**, **check-the-godot-api** and
**ship-a-release**. Ask in plain words ("fix: the price resets when...") and the matching one loads. Example
prompts for any agent are in `AGENTS.md` §16.

---

## Updating The Template

`python setup.py update-template` shows what the newest Godot++ would change;
`python setup.py update-template --apply` does it. Only the template's own files are touched (tools,
`setup.py`, SConstruct, CI, editor configurations, the test harness, `AGENTS.md`, the skills), and a file is
replaced only when your copy is exactly a version the template once shipped (checked against the template's git
history), so it never overwrites your edits: an edited file gets the new version beside it as
`<file>.template-new` to merge. Replaced files are backed up in `.template_backup/`. Your code, docs, icons,
tests, config and README are never touched. Then: `git diff` and `python setup.py check`.

A project made from a template older than the updater: clone the newest Godot++ next to it and run
`python path/to/godot-plus-plus/tools/update_template.py --project path/to/your-plugin --apply` once.

---

## The Interactive Menu

Run `python setup.py` with no command (in the folder with `SConstruct`) for the interactive menu:

```
Main Menu Categories:
  [0] Easy Setup (recommended): finds everything, builds and tests in one go
  [c] Custom Setup Wizard: choose every step yourself
  [1] Godot Engine & Version Settings
  [2] Plugin Configuration & Assets
  [3] Compilation & Build Settings
  [4] Advanced & Workflow Options
```

Type a number (or `c`) and press `Enter` to open it; `q` goes back.

```
Submenu: Godot Engine & Version Settings
  1. Change Godot Target Version
  2. Select Godot Engine Executable Path
  3. Update godot_cpp Submodule To Latest
  4. Select Godot Project Folder
  5. Manage Extra Project Folders (builds are copied there too)
  6. Link The Selected Godot For Editor Debuggers (.godot-bin)

Submenu: Plugin Configuration & Assets
  1. Rename Plugin
  2. Update Editor Node Icons
  3. Generate XML Documentation (regenerate, rebuild, verify in the editor)

Submenu: Compilation & Build Settings
  1. Compile Plugin Debug Build
  2. Compile Plugin Release Build
  3. Build For Another Platform (web, Android, Windows, macOS...)
  4. Check A Linux Build Runs On Other Machines (glibc, CPU level)
  5. Select Build Profile (none = whole Godot API; a profile only shrinks the binary)
  6. Edit A Build Profile's Classes (does not select it)
  7. Change LTO Mode For Release Builds
  8. Toggle Editor Build Target
  9. Toggle Debug Symbols (Allows Attaching Debugger)
  10. Clean Compiled SCons Build Artifacts

Submenu: Advanced & Workflow Options
  1. Hot Reloading Options
  2. Export Local Plugin Zip Release (Ready For Godot Asset Store)
  3. Export The Test Project For The Web And Open It In The Browser
  4. Update This Template To The Newest Godot++ Version
  5. Tutorials And Help With Godot C++
```

Every setting is saved in `tools/config.json` (committed: every clone builds the same way). The Godot editors
you picked on this computer go to `tools/config.local.json`, which git ignores, so nobody's paths reach the
repository. Every menu change can be undone from the same menu.

---

## Porting An Existing GDExtension Plugin

Moving a plugin that does not use Godot++ (or an old copy of it) onto the newest template:

1. Get the plugin's source (`old_plugin`) and a fresh copy of Godot++ (`new_template`). Show hidden files in
   your file explorer.
2. Move the hidden `.git` folder from `old_plugin` to `new_template` (this keeps the plugin's git history).
3. Move `doc_classes/` (if any), `LICENSE` and `README.md` from `old_plugin` to `new_template`.
4. Move the plugin's Godot project into `new_template/test_project` (or keep it anywhere and select it later
   with **Select Godot Project Folder**).
5. Move the icons into `new_template/icons/`, each named exactly like the C++ class it belongs to.
6. Move the C++ sources (`.cpp`, `.hpp`) into `new_template/src/`.
7. In `src/register_types.cpp`, rename the entry function (`GDExtensionBool GDE_EXPORT someName_init(...)`) to
   `plugin_name_init`, exactly like the template's:
   ```cpp
   GDExtensionBool GDE_EXPORT plugin_name_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
       GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
       init_obj.register_initializer(initialize_gdextension_types);
       init_obj.register_terminator(uninitialize_gdextension_types);
       init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);
       return init_obj.init();
   }
   ```
   Rename it in the plugin's `register_types` header too, or delete that header.
8. In a terminal in `new_template`, re-create the godot-cpp submodule inside the copied history:
   ```sh
   git submodule deinit -f godot-cpp
   rm -rf .git/modules/godot-cpp godot-cpp
   git rm -r --cached godot-cpp      # without it, the next line stops with "'godot-cpp' already exists in the index"
   git submodule add https://github.com/godotengine/godot-cpp.git godot-cpp
   git submodule update --init --recursive
   ```
9. `git status` and `git remote -v` should show your plugin's repository.
10. `python setup.py rename <your plugin name>`, then `python setup.py easy-setup`.

Compile errors after porting come from godot-cpp changes since the plugin was written, for example:
- `Math_PI` / `Math_TAU` became `Math::PI` / `Math::TAU` (use them, not `M_PI`: Godot's `real_t` may be `float`).
- RefCounted objects must be held in `Ref<>`, never a plain pointer.

`python setup.py api <Class>` shows today's name of anything that moved.

---

## Publishing Your Plugin

1. Commit and push (a build profile with only the classes you use shortens CI builds; optional).
2. On GitHub: **Actions** > **Build GDExtension Cross Platform Plugin** > **Run workflow**. Keep LTO on
   `auto`; if one platform's LTO fails, run it again with `none`.
3. When every job is green, open the run's **Summary** and download `finished_unzip_me`.
4. Inside is a zip named after your plugin, with an `addons/` folder, your README and LICENSE (the run's
   Summary shows a "Release package" warning while either is still the template's): upload it to the
   [Godot Asset Store](https://store.godotengine.org/), [itch.io](https://itch.io/) or a GitHub release.

People who download the zip directly unzip it and copy its `addons` folder into their Godot project's root.

The same run also uploads `test_project_unzip_me`: your `test_project/` with every built binary already
in `addons/<plugin>/`, plus README and `test_project/LICENSE` (MIT by default: put your name in it). Attach
it to a release so people can open it in Godot and try your plugin on any platform without building anything
(test suites and GUT are left out: `tools/test_project_zip_exclude.txt`). Locally: `python setup.py export`,
then `python setup.py export-test-project`.

### A GitHub release straight from CI

The workflow can publish the release itself, so you never download and re-upload the zips:

- **Push a version tag:** `git tag v1.0.0 && git push origin v1.0.0`. The workflow builds every platform and,
  when all jobs are green, makes a **draft** release `v1.0.0` with both zips attached and GitHub's generated
  notes (pull requests merged since your last release, and a link to every commit in between). Open **Releases**, read it over and press **Publish release**.
- **Or from Run workflow:** type the tag into **Release tag** (`v1.0.0`); untick **Release as a draft** to publish
  at once. A tag that does not exist yet is created at the commit you built.

A tag with a `-` (`v1.1.0-beta1`) becomes a pre-release. Running it again for a tag that already has a release
replaces that release's zips. If any platform fails to build, or the runtime check fails anywhere, no release is
made. The release is made with the
workflow's own token (`contents: write` on the final job only), so nothing has to be set up.

A local zip of what you built on this machine: `python setup.py export` (always `reloadable = false`). Before
you ship, run `python setup.py check` and, on Linux, `python setup.py sanitize` and
`python setup.py release-tests`.

### The build workflow in detail

**Run workflow** shows these options. The defaults are right for a release; you rarely change them.

| Option | Default | What it does |
|---|---|---|
| LTO mode (one per platform) | `auto` (`none` for threaded web) | Link-time optimization: smaller, faster libraries. If one platform fails only with LTO, rerun with `none` for it. |
| Use Cache | on | Reuses compiled files from the last run (see below). |
| Export the test project zip | on | Also uploads `test_project_unzip_me`. |
| Clear All Cache | off | Deletes every cache of the repository first, so this run compiles from scratch. |
| Runtime check Godot versions | empty | Exact Godot releases each build is run on (`4.7.2-stable,4.8-rc3`); empty picks them from your target. |
| Release tag | empty | Attaches both zips to the GitHub release of this tag (see above). Empty: no release. |
| Release as a draft | on | The new release waits on the Releases page for you to publish it. |

What to expect:

- **Time.** The first run compiles everything: 3-10 minutes per platform (the 15 platform jobs run side by
  side; the whole Godot API is compiled while no build profile is selected). Later runs take the unchanged
  files from the cache and are much faster.
- **Every build is run.** After compiling, each of the 15 jobs exports a fresh game with the library it just
  built and runs it (its own runtime check: Linux and Windows as desktop games, macOS on Apple Silicon and
  Intel, the web in headless Chromium, Android in an emulator, iOS built with Xcode), on each Godot version the
  run tests: a few minutes more per job. The game prints `Plugin successfully loaded on <OS>, <arch>, Godot
  <version>: <plugin>` from your C++ (the load check class in `register_types.cpp`), and the step fails without
  that line or on any error, warning or crash. A failing job keeps its log; nothing is merged or released.
- **Downloads.** `finished_unzip_me` (the plugin) and `test_project_unzip_me` are on the run's **Summary**
  page for seven days.
- **Logs stay short.** Each build step prints its progress, its warnings and, when it fails, the compiler
  errors. The whole compiler output of a failed build is the `build-log-<platform>` download on the Summary page.
- **The cache.** One per platform and branch (`.scons-cache`, GitHub > Actions > **Caches**). It holds only the
  files the last green build used, so it never grows; a rerun of the same commit reuses it as is. To start
  fresh, tick **Clear All Cache**, or delete caches on the Caches page. A cache is only a speed-up: a build
  without one gives the same libraries.
- **Failures.** A red job shows the error in its **Build** step. Fix it, push, and run the workflow again,
  or use **Re-run failed jobs** for a hiccup on GitHub's side. A notice that macOS runners may "experience
  longer queue times" only means GitHub is busy: the job waits for a free Mac and then runs normally. When
  GitHub gives up on a job it never started ("not acquired by Runner"), the **Retry jobs GitHub could not
  start** workflow re-runs it automatically (twice at most); a job that ran and failed is never retried.

---

## Tips And Pitfalls

1. Never modify godot-cpp's classes: write your own (inherit from theirs, or plain C++ classes that Godot never
   sees).
2. Godot's own source is the best reference for how something is done: https://github.com/godotengine/godot
3. Godot builds with C++17: keep it that way.
4. Every class Godot sees needs `GDCLASS`, `_bind_methods()` and a registration in `register_types.cpp`
   (`python setup.py new-class` does all three).
5. Hold RefCounted objects in `Ref<>`. Give every variable an initial value and reset pointers to `nullptr`
   after deleting what they point to.
6. Never bind a raw `Node *` / `Object *` parameter: a script may hand you a freed node. Bind a `Variant` and
   read it with `live_object<T>()` (`src/live_object.hpp`; why: `AGENTS.md` §5.3).
7. The whole Godot API is compiled by default (no build profile), so no class is ever "missing". When your
   features are done, a custom build profile strips the classes you do not use and speeds up compilation; if
   you later use a stripped class you get a compile error: select `none` again.
8. Compilers differ: a build that passes with GCC may fail with MSVC. `python setup.py portability` and the CI
   catch most of it before your users do.
9. Commit often and work on branches: linker errors and undefined behavior are much easier to bisect.
10. `.github/workflows/build-plugin.yml` chooses the platforms and architectures CI builds; the `.gdextension`
    file chooses which library Godot loads on each.
11. Linux libraries you ship must come from an old, generic distribution (see the CachyOS warning above).
12. Downloaded someone's plugin that uses Godot++? `python setup.py easy-setup` and it builds and tests.

---

## Troubleshooting

| Problem | Fix |
|---|---|
| `python` / `scons` / compiler "not found" | `python setup.py doctor` prints the install command for your OS. On Windows, tick **Add Python to PATH** in the installer. |
| The editor shows old class docs | **Project > Reload Current Project** (an open editor never reloads the class reference). |
| `Can't open dynamic library` / the plugin does not load on another Linux machine | Built on a newer distribution than the player's: `python setup.py check-binary`, and ship the CI-built library. |
| "illegal instruction" crash on another PC | The same: a library built on CachyOS or a similar optimized distribution. |
| A web export shows a blank page | Serve it with `python setup.py serve-web` (threaded exports need COOP/COEP headers), and build with the Emscripten version your Godot uses. |
| `build-web` refuses to start | Your Emscripten does not match your Godot; it prints the exact `emsdk install` / `activate` line. |
| Godot crashes when loading the library right after a web build | Rebuild: the tools regenerate godot-cpp's bindings when you switch between web and desktop. |
| "class not found" when compiling | A build profile stripped that class: `python setup.py` > `[3]` > **Select Build Profile** > `none`. |
| Tests refuse to run: "src/ changed after the last successful build" | The last build failed: fix the compile error, `python setup.py build-debug`. |
| A Zed task says `python3` not found (Windows) | Install Python with the Python install manager, or replace `python3` with `python` in `.zed/tasks.json`. |
| clangd shows errors on comments (Linux/macOS) | Add a `.clangd` file: `CompileFlags: {Add: [-Wno-unknown-warning-option], Remove: [-m*, -f*]}` |
| Breakpoints are never hit | Build with debug symbols, and start Godot from `.godot-bin/` (`python setup.py link-godot`). |
| A GitHub build job is red | Open its **Build** step: the compiler errors are listed at the end. The full output is the `build-log-...` download on the run's Summary page. |
| A GitHub job says "The job was not acquired by Runner" | GitHub had no free machine (usually macOS). The **Retry jobs GitHub could not start** workflow re-runs such jobs by itself (twice at most); if it still fails, use **Re-run failed jobs** later. |
| `finished_unzip_me` is gone from an old run | Artifacts are kept for one day: run the workflow again. |
| `godot --headless --import` of a fresh project exits with code 134 | A Godot bug with every GDExtension: on a project's very first import Godot aborts at shutdown, after the import finished. The import is complete: run it again and it exits with 0. |

---

## Support And Credits

If you find this template useful:
- **Leave a star on the repository**
- Support me on [Ko-fi](https://ko-fi.com/realnikich) or [Patreon](https://patreon.com/realnikich)
- GDExtension tutorials on my YouTube channel: https://www.youtube.com/@realnikich
- [Follow me on X (Twitter)](https://x.com/realNikich) · [Follow me on Bluesky](https://bsky.app/profile/realnikich.bsky.social)

This template builds on the official [godot-cpp](https://github.com/godotengine/godot-cpp) and
[godot-cpp-template](https://github.com/godotengine/godot-cpp-template): star them as well.
