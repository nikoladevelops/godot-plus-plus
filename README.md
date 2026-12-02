# Godot++: The Ultimate C++ GDExtension Template

The easiest way to develop, compile, and distribute C++ plugins for Godot Engine.

Godot++ is a user-friendly Godot GDExtension template designed to streamline C++ development for the Godot Engine. Unlike complex manual configurations, this template uses a powerful `setup.py` automation script, making it the perfect choice for any developer.

Stop fighting with build systems and start building high-performance plugins today.

---

## Why Choose Godot++?

- **Zero Configuration:** Use the automated `setup.py` to initialize submodules, set library names, and configure entry points instantly.

- **Cross-Platform Automation:** Built-in GitHub Actions compile your code for `Windows`, `macOS`, `Linux`, `Android`, `iOS`, and `Web` automatically.

- **Performance Optimized:** Automatically applies Link-Time Optimization (LTO) for high-performance release builds.

- **Professional Workflow:** Full support for `compile_commands.json` to enable high-quality IntelliSense via Clangd.

- **Tested Like A Real Product:** A headless, leak-checked GUT test harness, an editor smoke run, AddressSanitizer + UBSan runs, a portability check that catches MSVC-only errors on any OS, and CI that builds and tests on Linux, Windows and macOS against several Godot versions.

- **Agent Ready:** Every tool runs without prompts (`python setup.py test`, `build-debug`, `check`...), and `AGENTS.md` gives AI coding agents (and new contributors) the rules, commands and Godot facts that keep a GDExtension crash-free.

- **Production Ready:** End-users get a simple, plug-and-play experience. See this template in action with [BlastBullets2D](https://github.com/nikoladevelops/godot-blast-bullets-2d).

---

## Quick Start

Install the prerequisites for your system (one time), then three commands take
a fresh copy of the template to a configured, built and tested plugin.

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

Then, in your copy of the template (see [How to use](#how-to-use) for creating it):
```sh
git submodule update --init --recursive
python setup.py doctor            # optional: what is installed, what is missing, how to get it
python setup.py easy-setup        # python3 on Linux/macOS if python is not Python 3
```

**Easy Setup** checks your tools (and prints the exact install command for
anything missing), pins godot-cpp to its newest stable release, finds your
Godot editor, targets the newest Godot API your Godot can load, uses the whole
Godot API (no "class not found" surprises), links Godot for the editor
debuggers, builds the plugin and runs the test suites. When it prints
`Ready. Your extension builds and its tests pass.`, you are set. Prefer to
choose every step yourself? `python setup.py` > `[c] Custom Setup Wizard`.

### Your daily loop

1. Write C++ in `src/`.
2. Build: `python setup.py build-debug` (or the **Build: debug** button in your editor, below).
3. In the open Godot editor: **Project > Reload Current Project** (hot reload is
   off by default: a hot reload at a fresh project's first launch corrupted the
   heap in 5 of 20 editor launches, and an open editor never refreshes the class
   reference after a docs-only rebuild).
4. Test: `python setup.py test`. Before you commit: `python setup.py check`.

---

## Buttons In Your Editor

Every button runs a `python setup.py` command, so an editor does exactly what the terminal does.
The three builds have plain names everywhere:

| Button | What it builds |
|---|---|
| **Build: Debug** | the debug library the Godot editor and the tests load |
| **Build: Debug With Debug Symbols (for debugging)** | the same, plus symbols so a debugger can stop on your C++ lines |
| **Build: Release** | the optimized library a game ships |

**VS Code**
- **Ctrl+Shift+B**: pick a build from the three above (plus Web).
- **Terminal > Run Task**: every task (tests, all gates, docs, open the editor, run the game, web export, doctor).
- **F5** (Run and Debug): "Debug Godot Editor" or "Debug Godot Game" for your OS (gdb on Linux, CodeLLDB on
  macOS, the Visual Studio debugger on Windows). Each builds with debug symbols first, then starts Godot with
  your C++ under the debugger: breakpoints in `src/` stop. "Attach To Running Godot" attaches instead.

**Zed** has no toolbar buttons for tasks; it has a task picker and the debugger:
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

The debuggers start Godot from `.godot-bin/` (a link to the Godot you selected, made by Easy Setup, by "Select
Godot Engine Executable Path", or by `python setup.py link-godot`; gitignored, so no personal path is
committed). The VS Code recommendations include clangd (IntelliSense) and Microsoft's C/C++ extension for its
debuggers only (its IntelliSense is off in `.vscode/settings.json`, so the two never fight). All of these files
are generated from one list (`tools/editor_configs.py`): add a task there and run
`python setup.py editor-configs`. On Windows, if `python3` is not found by a Zed task, use the Python install
manager or replace `python3` with `python` in `.zed/tasks.json`.

---

## Command Reference

Every tool also runs without the menu and without prompts (scripts, CI, AI agents):

| Command | What it does |
|---|---|
| `python setup.py doctor [--platform P\|all]` | What is installed and what is missing, with the exact install command for your OS; finds an Android SDK or emsdk in its usual folder even without ANDROID_HOME / PATH (and `build` then uses it). |
| `python setup.py easy-setup` | Fresh clone -> configured, built and tested (see Quick Start). |
| `python setup.py new-class Weapon --base Resource` | Writes `src/weapon.hpp/.cpp` (a validated example property, `_notification` for Nodes), registers it, adds its test suite. `--dry-run` previews, `--remove` undoes it. |
| `python setup.py api Node2D [--filter pos] [--inherited]` / `api --search mouse` | The real Godot API of your target version with godot-cpp's C++ types and the `#include` to add: no guessing method names. |
| `python setup.py build-debug` | Debug library for this machine (the editor and the tests use it). Exit code 1 = the build failed. |
| `python setup.py build-release` | Release library a game ships (LTO per your setting); on Linux it also says whether other machines can run it. |
| `python setup.py build [--platform P] [--arch A] [--release] [--debug-symbols] [--threads yes\|no] [--lto M]` | Any platform and architecture (see [Compiling For Every Platform](#compiling-for-every-platform)). |
| `python setup.py build-web` | Debug web build; checks your Emscripten matches your Godot. |
| `python setup.py test` | Every GUT suite headless, each file in its own Godot process. A file fails on a failed assert, an unexpected error or warning, a leaked object/RID/resource, an orphan node or a script error. `--suite <name>`, `--full`, `--changed-only`, `--report`. |
| `python setup.py self-test` | Proves the harness still works: a canary that must pass, canaries for failures, error mismatches and leaks that must be caught. |
| `python setup.py test-tools` | The template's own tool tests (any OS). |
| `python setup.py editor-smoke` | A throwaway copy of the test project in a headless editor runs the `@tool` probes in `test_project/tests/editor_smoke/` (code that only runs in the editor, and that your class reference shows its docs). |
| `python setup.py probe -c 'probe("price", ItemData.new().price)'` | Ask the engine and your built plugin a question; prints the answer and every error it caused. |
| `python setup.py release-tests` | The suites against the release library (Linux, Windows): optimizer-only bugs show up here. |
| `python setup.py sanitize` | The suites under AddressSanitizer and UndefinedBehaviorSanitizer (Linux, GCC): use-after-free, overflows, bad casts, with file:line. |
| `python setup.py format [--check]` | clang-format the C++ in `src/` (Godot's style). |
| `python setup.py portability` | Catches, on any OS, the C++ only MSVC or Clang reject. |
| `python setup.py docs [--check]` | The class reference in one go: build, regenerate `doc_classes/*.xml`, list what is undocumented, rebuild, verify in an editor that Help shows it. |
| `python setup.py check` | Every local gate in order (tool tests, format, portability, build, self-test, suites, editor smoke); stops at the first failure. |
| `python setup.py editor` / `run` | Open `test_project` in the Godot editor / run its main scene; prints the pid for a debugger. |
| `python setup.py export-web` / `serve-web` | Export the test project for the web and open it in your browser (see [Web](#web)). |
| `python setup.py check-binary` | Will a built Linux library run on other people's machines? (glibc version, CPU level) |
| `python setup.py rename <name>` | Rename the plugin everywhere (manifest, entry symbol, addon folder, config). |
| `python setup.py update-icons` / `export` | Install `icons/*.svg` into the addon / zip the plugin into `releases/` (always `reloadable = false`). |
| `python setup.py link-godot` / `sync` | Link the selected Godot for the debuggers / copy the build into your extra project folders. |
| `python setup.py editor-configs [--check]` | Rewrites the VS Code / Zed / Rider buttons from `tools/editor_configs.py`. |
| `python setup.py update-template [--apply]` | Update the template's tools to the newest Godot++ (see [Updating The Template](#updating-the-template)). |

The tests find Godot through `$GODOT_BIN`, the path you selected in the menu,
or `godot` on PATH (on Windows use the `*_console.exe` build so output reaches
the terminal). Optional tools, only for the commands that use them:
`clang-format` (`pip install clang-format`), `ruff` and `basedpyright` for the
Python tools, GCC on Linux for `sanitize`, Emscripten for web builds.

---

## Compiling For Every Platform

| Target | Command | Needs |
|---|---|---|
| This machine (debug / release) | `python setup.py build-debug` / `build-release` | the compiler from Quick Start |
| Windows x86_64 / x86_32 / arm64 | `python setup.py build --platform windows --arch x86_64` | MSVC on Windows (or MinGW from Linux/macOS: `use_mingw=yes`; LTO needs MSVC) |
| Linux x86_64 / x86_32 / arm64 / arm32 | `python setup.py build --platform linux --arch x86_64` | GCC or Clang (32-bit: `gcc-multilib g++-multilib`) |
| macOS (universal) | `python setup.py build --platform macos` | Xcode on a Mac |
| iOS | `python setup.py build --platform ios` | Xcode on a Mac |
| Android arm64 / arm32 / x86_64 | `python setup.py build --platform android --arch arm64` | Android SDK + NDK, `ANDROID_HOME` set |
| Web (threads on / off) | `python setup.py build-web --threads yes` / `--threads no` | Emscripten matching your Godot (see [Web](#web)) |
| Every platform at once | GitHub > Actions > **Build GDExtension Cross Platform Plugin** > Run workflow | nothing local |

`python setup.py doctor --platform all` tells you which of these this machine can build and what to install
for the rest. A build for another platform stops at once with the fix when its toolchain is missing.

Add `--release` for a release build and `--debug-symbols` for a build a
debugger can step through. Switching between a web build and a desktop build
in the same checkout is safe: the tools regenerate godot-cpp's bindings when
the target's pointer size changes (a 64-bit build on top of web bindings used
to crash Godot on load).

GitHub Actions also run in **private** repositories (they use your account's
free Actions minutes; macOS minutes count 10x). Public repositories run them for free.

> ⚠️ **Linux builds from CachyOS (and other distributions built for newer
> CPUs) do not run on normal systems.** godot-cpp links the C++ standard library
> statically, and those distributions ship one compiled for newer CPUs. Measured
> on CachyOS: a plugin compiled for baseline x86-64 still carried 135 AVX-512
> instructions and needed glibc 2.38, so it crashes with "illegal instruction"
> on CPUs without AVX-512 and refuses to load on Ubuntu 22.04/24.04. Run
> `python setup.py check-binary` (release builds and exports run it for you)
> and ship the Linux libraries the GitHub workflow builds (Ubuntu 22.04,
> glibc 2.35, baseline x86-64: verified portable). Your local build is fine
> for your own testing.

### Web

A web plugin is a side module of Godot's web build, so it must be built with
the **same Emscripten version** as Godot's web export templates:

| Godot | Emscripten |
|---|---|
| 4.5, 4.6, 4.7 | 4.0.11 |
| 4.8 | 6.0.12 |

```sh
git clone https://github.com/emscripten-core/emsdk.git && cd emsdk
./emsdk install 4.0.11 && ./emsdk activate 4.0.11
source ./emsdk_env.sh            # Windows: emsdk_env.bat
cd <your project> && python setup.py build-web
python setup.py export-web       # exports test_project and opens it in your browser
```

`build-web` refuses a mismatched Emscripten and says which one to install;
the CI workflows use the same table (`tools/build.py`). `export-web` builds
the `.wasm` it needs, adds a web export preset with **GDExtension support on**
(Godot's web exports load no extension without it), exports, and serves the
game with the headers threaded web exports need (a plain `python -m
http.server` sends neither, so threaded exports stop at a blank page). Godot's
web export templates must be installed (Editor > Manage Export Templates).

---

## Debugging C++

1. `python setup.py build --debug-symbols`
2. Start Godot under your debugger: the editor buttons above, or any debugger
   on the pid `python setup.py run` prints, or a terminal:
   `gdb -ex "break ItemData::set_item_name" -ex run --args .godot-bin/godot --path test_project`
3. Breakpoints in `src/` stop with full source and arguments.

---

## Testing, Memory And Crash Safety

- **Your tests** live in `test_project/tests/` (start from `test_item_data.gd`,
  the example class's suite) and extend `ExtensionTest`: a GUT base class with
  exact error and warning assertions (`expect_error_sequence([...])`) and an
  orphan and unclaimed-warning check after every test. GUT is vendored in
  `test_project/addons/gut/` (MIT).
- **Editor-only code** gets a probe in `test_project/tests/editor_smoke/`.
- **Leaks:** every test file runs with Godot's exit leak report; a leaked
  object, RID or resource fails the file.
- **Memory errors:** `python setup.py sanitize` runs the suites under
  AddressSanitizer and UBSan (Linux + GCC) and reports use-after-free,
  overflows and bad casts with file and line. Valgrind and fuzzing
  instructions are in `AGENTS.md` (§8, §9).
- **CI** (`.github/workflows/tests.yml`, every push): Python lint and strict
  types, the test lint and the C++ format check; the tool tests on Linux,
  Windows and macOS (and Python 3.10); the plugin built and tested on Linux
  (GCC), Windows (MSVC) and macOS (Clang) against Godot 4.7.2 and 4.8-rc1
  (add a release candidate to the matrix the day it is out); web builds;
  portability, GNU-unique-symbol, editor smoke and release-library checks on
  Linux; sanitizers weekly.

---

## Documentation (Class Reference)

`python setup.py docs` builds, regenerates `doc_classes/*.xml` (your
descriptions are kept, new members are added empty), lists everything still
undocumented, rebuilds (the docs are compiled into the plugin) and opens a
headless editor to check that Help shows every class description. An editor
that is already open keeps the class reference it loaded: use **Project >
Reload Current Project**. Write descriptions in the XML with BBCode
(`[method ItemData.print_node_name]`, `[member ItemData.price]`, `[param node]`).

---

## AI Agents

`AGENTS.md` (also read by Claude Code through `CLAUDE.md`) is written so that
any coding agent, strong or weak, can follow it mechanically: the commands,
the red -> green work loop with the exact output that means "done", a fix
protocol, a decision table, playbooks (add a class, a property, a test, an
editor probe, a platform), compiled-and-probed C++ binding snippets, the
preprocessor defines, crash-prevention rules, memory and fuzzing recipes,
Godot facts found the hard way, rules for automated bug hunters, and rules
for weaker models (never claim an unseen result, never invent an API or a flag).

What keeps an agent from guessing:
- `python setup.py api <Class>` answers what exists in YOUR Godot version, with
  godot-cpp's C++ types (checked against godot-cpp's generated headers).
- `python setup.py new-class` writes a class the right way the first time.
- `python setup.py probe` asks the engine; `python setup.py check` is the one
  "am I done" answer.
- Every command answers `--help` without doing anything, and none ever waits
  for input (`GODOTPP_NONINTERACTIVE=1` is set by `python setup.py <command>`).

Claude Code also gets skills in `.claude/skills/`: **fix-a-bug**,
**add-a-class**, **check-the-godot-api** and **ship-a-release**. Ask in plain
words ("fix: the price resets when...") and the matching one loads. Example
prompts for any agent are in `AGENTS.md` §16.

---

## Updating The Template

`python setup.py update-template` shows what the newest Godot++ would change;
`python setup.py update-template --apply` does it. Only the template's own
files are touched (tools, `setup.py`, SConstruct, CI, editor configurations,
the test harness, `AGENTS.md`), and a file is replaced only when your copy is
exactly a version the template once shipped (checked against the template's
git history), so it never overwrites your edits: an edited file gets the new
version beside it as `<file>.template-new` to merge. Replaced files are backed
up in `.template_backup/`. Your code, docs, icons, tests, config and README are
never touched. Then: `git diff` and `python setup.py check`.

A project made from an older template has no updater yet; run it once from a
fresh copy of the template: `python path/to/godot-plus-plus/tools/update_template.py --project path/to/your-plugin --apply`.

---

## Built-In Tooling (The Menu)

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
--------------------------------------------------
  1. Change Godot Target Version
  2. Select Godot Engine Executable Path
  3. Update godot_cpp Submodule To Latest
  4. Select Godot Project Folder
  5. Manage Extra Project Folders (builds are copied there too)
  6. Link The Selected Godot For Editor Debuggers (.godot-bin)
  q. Back to Main Menu
--------------------------------------------------
```

```
Submenu: Plugin Configuration & Assets
--------------------------------------------------
  1. Rename Plugin
  2. Update Editor Node Icons
  3. Generate XML Documentation (regenerate, rebuild, verify in the editor)
  q. Back to Main Menu
--------------------------------------------------
```

```
Submenu: Compilation & Build Settings
--------------------------------------------------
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
  q. Back to Main Menu
--------------------------------------------------
```

```
Submenu: Advanced & Workflow Options
--------------------------------------------------
  1. Hot Reloading Options
  2. Export Local Plugin Zip Release (Ready For Godot Asset Store)
  3. Export The Test Project For The Web And Open It In The Browser
  4. Update This Template To The Newest Godot++ Version
  5. Tutorials And Help With Godot C++
  q. Back to Main Menu
--------------------------------------------------
```

---

## Requirements

To use Godot++, make sure you have the following tools installed and configured on your system.

### 1. GitHub Account & Git

* [GitHub Account](https://github.com/): Required if you plan to use GitHub Actions for automated cross-platform compilation.
* [Git](https://git-scm.com/downloads) latest version, available in your **system environment PATH**: Installed on your machine and configured with your credentials so you can push changes to your remote repository.

### 2. Python & SCons (Build System)

- [Python](https://www.python.org/) latest version, available in your **system environment PATH**.

	- **Windows**: During the Python installer setup, make sure to check the box that says "Add Python to PATH" at the very bottom of the installer window. If you missed this, re-run the installer, choose "Modify", and check it.
	- **macOS**: `brew install python` (via Homebrew) or download from python.org.
	- **Arch Linux** / **CachyOS**: `sudo pacman -S python`
	- **Ubuntu** / **Linux Mint** / **Pop!_OS** / **Debian**: `sudo apt install python3 python3-pip`
	- **Fedora** / **RHEL** / **CentOS**: `sudo dnf install python3 python3-pip`

- [Scons](https://scons.org/) latest version, available in your **system environment PATH**.

	- **Windows**: `python -m pip install scons`
	- **macOS**: `python3 -m pip install --user scons` (or via Homebrew: `brew install scons`)
	- **Arch Linux** / **CachyOS**: `sudo pacman -S scons`
	- **Ubuntu** / **Linux Mint** / **Pop!_OS** / **Debian**: `sudo apt install scons`
	- **Fedora** / **RHEL** / **CentOS**: `sudo dnf install scons`
	- **Other Linux / Fallback**: `python3 -m pip install --user scons`

### 3. C++ Compiler
Make sure your compiler is installed and available in your **system environment PATH**.

* **Windows:** MSVC (Microsoft Visual C++) via Visual Studio or Build Tools.
> ⚠️ **Important Windows Warning:** You must use **MSVC** if you want Link-Time Optimization (LTO) for release builds. LTO is broken or unsupported when using MinGW on Windows.


- **macOS**: Clang (included with Xcode Command Line Tools: `xcode-select --install`).

- **Linux**: GCC or Clang (install your distro's standard development group):

	- **Arch Linux** / **CachyOS**: `sudo pacman -S base-devel`
	- **Ubuntu** / **Linux Mint** / **Pop!_OS** / **Debian**: `sudo apt install build-essential`
	- **Fedora** / **RHEL** / **CentOS**: `sudo dnf groupinstall "Development Tools"`

### 4. Code Editor

* **[Visual Studio Code](https://code.visualstudio.com/)** (with Clangd extension, I don't recommend the Microsoft one it's not as smart)
* **[Zed](https://zed.dev/)** (works with Clangd by default; tasks and debug configurations included in `.zed/`)
* **[Rider](https://www.jetbrains.com/rider/)** (build and test run configurations included in `.run/`)
* Any other editor that supports C++ and `compile_commands.json` 


If your editor ever fails to find header files automatically, here are the paths you can manually point it to. *(Visual Studio Code **will not** need these as long as you use the recommended Clangd extension).*

```text
${workspaceFolder}/godot-cpp/gdextension/
${workspaceFolder}/godot-cpp/gen/**
${workspaceFolder}/godot-cpp/include/**
${workspaceFolder}/godot-cpp/src/**

${workspaceFolder}/src   -> usually where you write all your code

```

---

## How to Test If Everything Is Set Up Correctly

Before moving on, open your terminal (Command Prompt, PowerShell, or Bash) and run the following check commands. **If every command returns a version number or success message without errors, you are golden!**

* **Check Git:**
```bash
git --version

```


*(Expected: prints something like `git version 2.4x.x`)*
* **Check Python:**
```bash
python --version

```


*(Expected: prints your Python version)*
* **Check SCons:**
```bash
scons --version

```


*(Expected: prints the SCons version and path)*
* **Check C++ Compiler:**
* *Windows (MSVC):* Open the **Developer Command Prompt for VS** (not regular cmd) and type:
```cmd
cl

```


*(Expected: prints Microsoft C/C++ optimizing compiler info)*
* *macOS / Linux (Clang/GCC):*
```bash
clang --version
```
or
```
gcc --version

```


*(Expected: prints compiler version details)*



---


## How to use

You can choose to watch this tutorial for beginners - https://www.youtube.com/watch?v=I79u5KNl34o
##

1. To use this template, log in to GitHub and click the green <b>"Use this template"</b> button at the top of the repository page (not the clone button).
This will let you create a copy of this repository with a clean git history. Please ensure you set it to public if you want to use GitHub Actions for cross platform compilation **FOR FREE**, without facing any problems.

- There is no need for you to upload the actual Godot Project inside the repository and leak all your code, it can totally be an external project that you link to using the tool script helper called `Select Godot Project Folder` and pasting a valid path there, this way only performance critical C++ code is made public. [More information on GitHub Actions](https://docs.github.com/en/billing/concepts/product-billing/github-actions). Choosing a build profile will really speed up compilation and it will also avoid wasting resources on your local machine as well as on GitHub's machines.

- You could choose to avoid GitHub Actions completely and just use the tool script helper `Export Local Plugin Zip Release (Ready For Godot Asset Store)`, but this will only pack the current compiled binaries. It is totally possible to compile from Windows to Linux using WSL, to web using Emscripten as well as to Android, however for macOS and iOS you will most likely struggle unless you own a device.

2. From now on you will work <b>in your own repository</b> - open it inside your browser, we are gonna make some slight changes

3. Modify the <b>`README.md`</b> file by clearing it and writing something useful about the code you're about to write

4. <b>REPLACE THE `LICENSE` CONTENT</b> with the correct license

5. Clone <b>your own repository</b> that you just made

6. Open <b>`Visual Studio Code`</b> inside the directory you just cloned (where <b>`setup.py`</b> is located)

7. Install the recommended extensions VS Code offers (clangd for IntelliSense; Microsoft's C/C++ extension is used only for its debuggers, its IntelliSense is switched off by the workspace settings so it never fights clangd)

8. The extensions that we are going to use for VS Code are the following:

File is called <b>`.vscode/extensions.json`</b>: clangd, Python, cpp-helper, the C/C++ extension (debuggers), CodeLLDB (macOS/Linux debugging) and godot-tools.

Basically instead of Microsoft's extension for C++, we are going to use the `Clangd` extension which is far superior for intelisense, when you install it, it will offer to install the language server as well, click yes you need that as well


9. Run the <b>`setup.py`</b> script
    - Open your command line terminal where <b>`setup.py`</b> is located (You can use the VS Code terminal too)
    - Run `python setup.py` command inside the terminal to run the script

10. Type `0` and press `Enter` for the **Easy Setup** (or run `python setup.py easy-setup` directly). It finds everything it can, asks only for what it cannot (your Godot editor's path, if it is not on PATH), builds the plugin and runs the tests. `c` opens the Custom Setup Wizard if you want to choose every step yourself. Then rename your plugin: `python setup.py rename my_plugin`.

Warning: The first time you compile and the VS Code project is open, the Clangd extension will try to read and cache a lot of the information about your classes that were generated inside compile_commands.json by beginning to index them (you will actually notice that at the bottom left of your Visual Studio Code window). So before beginning to write code, please wait for everything to finish.

If everything went well, then every time you type a godot class (example : `Sprite2D`), you should get intelisense as well as auto header includes.
Usually header includes that come from an external library should be with angle brackets, but even if you leave the godot-cpp headers with double quotes, it's still fine so don't worry about it


Note: I've excluded a lot of the files from the explorer that are unnecessary, but you can always unhide some of them by going inside `.vscode/settings.json` and modifying the values there from true to false


Warning: If you are on Linux or macOS and see <b>any weird errors that don't make sense (like seeing detected errors on comments)</b>, but your code compiles perfectly fine, then ensure you have a `.clangd` file inside your VS Code directory and paste this inside if it's not already there:

```
CompileFlags:
  Add: -Wno-unknown-warning-option
  Remove: [-m*, -f*]
```

Instead of VS Code, you could try using [Zed](https://zed.dev/), it is insanely fast and it works with Clangd by default.


After the initial setup is done, you can select option `3` and see code compilation options. Every time you make a change in your code, you have to save your file and then re-compile.

---

## WARNING
1. Don't modify the godot-cpp classes, always make your own - you can choose to inherit from theirs or use pure C++ classes (pure classes won't be exposed to Godot)
2. If you need source code of some classes, check [Godot Engine's source code](https://github.com/godotengine/godot)
3. Godot uses C++ 17 currently, so keep it that way for compatibility
4. When making brand new classes ensure you use `GDCLASS`, and `bind_methods()` and finally ensure you register the actual class inside `register_types.cpp` or else it won't be visible inside the editor
5. Usually when you are writing C++ code, the selected Godot project should be open - you write some C++ code, then compile and you repeat that over and over. Hot reload is off by default (it corrupted the heap on some first editor launches), so after a build use <b>Project -> Reload Current Project</b>: it takes seconds and also refreshes the class reference, which an open editor never reloads after a docs-only change.
6. You can edit the `.github/workflows/build-plugin.yml` file and add or remove operating systems and architectures for which you want to compile your plugin. You can also modify the `.gdextension` file which is responsible for loading the binaries.
7. By default the whole Godot API is compiled (no build profile), so no class is ever "missing". When your features are done, a custom build profile strips the classes you do not use and speeds up compilation locally and in GitHub Actions. Switching profiles regenerates godot-cpp's bindings automatically; if you then use a class the profile stripped, you get a compile error: select `none` (or a bigger profile) again.
8. Linker issues and undefined behavior are horrible in C++, so regularly make commits and work on different branches with Git or you will lose valuable time investigating magical bugs
9. To avoid undefined behavior always set your variables to an initial value, pointers should be `null` and when deleting objects you should set all pointers that point to them again back to `null`.
10. Use `python setup.py docs` for documentation: it builds first (the doctool reads the classes from your compiled plugin, and an unbuilt plugin would drop your XML files), keeps every description you wrote, lists what is still undocumented and checks the result in an editor.
11. If you have no idea how to expose certain things to the engine you can always look at other project's source code as inspiration - [BlastBullets2D](https://github.com/nikoladevelops/godot-blast-bullets-2d)
12. Some compilers are more strict than others, it's entirely possible for some builds to work while others fail, research the issue and what you are doing wrong and resolve it.
13. For objects that inherit `RefCounted` always use `Ref<>` smart pointer to store them or you will get errors.
14. There is no need for you to expose all your source code to a public GitHub repository, instead you can use the helper script and change the Godot Project from `test_project` to an external one that is not inside the repository.
15. If you download someone's GDExtension source code and it uses Godot++, just run `python setup.py easy-setup` and you have everything configured, built and tested - that's why Godot++ is so easy.
16. Linux libraries you ship must come from an old, generic distribution (the GitHub workflow uses Ubuntu 22.04): see the CachyOS warning in [Compiling For Every Platform](#compiling-for-every-platform). `python setup.py check-binary` tells you.
17. Before you ship, run `python setup.py check` (every gate) and, on Linux, `python setup.py sanitize` and `python setup.py release-tests`.

---
## How To Update An Old GDExtension Plugin To Use This Template

If you've already used GDExtension or you have found a plugin that does not use the latest version of this template you can follow these instructions to port it:

1. Download or clone the source code of the plugin you are trying to port along with the new version of Godot++

- `old_plugin_folder` - this refers to the folder of the plugin you are trying to port

- `new_template_folder` - this refers to the folder of the latest Godot++ template version


2. Make sure that your file explorer can see hidden files and folders (there is a setting in Windows File Explorer that you need to check)
3. Move the hidden `.git` folder FROM `old_plugin_folder` TO `new_template_folder`
- This will keep your original plugin git history 
4. If `doc_classes` folder exists, then move it FROM `old_plugin_folder` TO `new_template_folder`
- This will keep the old documentation XML files of the plugin
5. Move `LICENSE` and `README` files FROM `old_plugin_folder` TO `new_template_folder`
6. If there is a godot project that the plugin has inside `old_plugin_folder`, then copy all files and move them inside `new_template_folder`'s `test_project` folder
- Optional, you can now externally link your godot project without the need of it being in the same directory as your github repository, so this depends on your preference
7. If there are any icons that the plugin uses from `old_plugin_folder` then move them all inside `new_template_folder`'s icons root folder. It's important to rename them so that each icon's name matches the C++ custom class that it belongs to.
- After initial setup you will have to run the icons python script helper later, so that the folder gets scanned and those icons loaded properly.
8. Move all source code files (`.cpp` and `.hpp` files) from `old_plugin_folder` TO `new_plugin_folder`.
9. Now that you have moved all those source files TO `new_plugin_folder`, open up the `register_types.cpp` and search for a function that looks like this 

```
GDExtensionBool GDE_EXPORT  someName_init...
```

replace it with

```
// Initialization
	GDExtensionBool GDE_EXPORT plugin_name_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization)
	{
		GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
		init_obj.register_initializer(initialize_gdextension_types);
		init_obj.register_terminator(uninitialize_gdextension_types);
		init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);

		return init_obj.init();
	}
```
- It's very important that the function's name is renamed to `plugin_name_init`
- Rename the function inside the `register_types.h` header file or you can straight up delete the file


10. Open command terminal in `new_template_folder` directory.

**De-initialize and clear out the broken submodule tracking:**

```
git submodule deinit -f godot-cpp
rm -rf .git/modules/godot-cpp
rm -rf godot-cpp
```

**Remove the old submodule entry from Git's index**, then **re-add the `godot-cpp` submodule** so Git recreates the correct references inside your copied `.git` history (without `git rm --cached`, `git submodule add` stops with "'godot-cpp' already exists in the index"):

```
git rm -r --cached godot-cpp
git submodule add https://github.com/godotengine/godot-cpp.git godot-cpp
git submodule update --init --recursive
```

9. Run `git status` and if it manages to recognize your template as your plugin repository then you've done your job

You can also verify whether it points to the right remote repository by running 

```
git remote -v
```


10. Open your terminal and run `python setup.py easy-setup` (or `python setup.py` and option `0`). Then bring the template's newest tooling in, if your copy is older: `python setup.py update-template --apply`.

If you get any errors when you reach the compilation step, it means that there were breaking changes in the latest `godot_cpp` and you have to resolve them in your code


Here are some examples:

- Legacy macro-style constants (`Math_PI`, `Math_TAU`) have been phased out or cleaned up in favor of proper class-scoped static constants (`Math::PI` and `Math::TAU`). You should **avoid** using `M_PI` because it is strictly a `double`. Godot uses `real_t`, which can compile as either `float` or `double` depending on your build configuration, making Godot's native `Math` constants the correct choice

- Now godot_cpp is stricter and forces you to use Ref<> instead of plain simple pointers when dealing with ref counted objects (anything that inherits RefCounted class) - you will get a bunch of errors when doing `memnew` and storing a RefCounted object in a plain pointer instead of a Ref<> pointer. This is a very good change by the Godot team that enforces correct behavior

There are many more possible errors that you might get depending on how old the plugin you're porting is.


---

## My C++ GDExtension Plugin Is Ready, I Want To Publish It

1. Commit and Push your code to remote (It's a good idea to switch to a custom generated build profile to speed up compilation before this)
2. Go to the GitHub Actions tab on your repository
3. Run the <b>"Build GDExtension Cross Platform Plugin"</b> workflow and leave LTO(Link-Time Optimization) as `auto` for best results. If LTO fails switch to using `none` for the platform.
4. When everything is in green color it means success, if it's red then you need to resolve your errors and push again.
5. Refresh the page and click on `Summary`.
6. Download the `finished_unzip_me`, unzip it somewhere.
7. You will receive another zip (named after your plugin) that you can upload to [Godot Asset Store](https://store.godotengine.org/) / [Itch.io](https://itch.io/) or GitHub as release.
- The zip includes an `addons` folder and that's recommended for the Godot Asset Store so no need to make changes.
- The zip includes the README and LICENSE files copied from your repository, so ensure they are correct before publishing.

If the user is downloading your plugin zip straight from your repository (instead of using the Godot Asset Store), he should unzip your zip, open the plugin folder, copy the `addons` folder and paste it inside his Godot project root directory.

---

## Support
If you wish to support me you can do so here - https://ko-fi.com/realnikich or https://patreon.com/realnikich

If you find this template useful:
- <b>Leave a Star on the repository</b>
- Expect <b>GDExtension Tutorials</b> on my YouTube channel - https://www.youtube.com/@realnikich
- [Follow me on X (Twitter)](https://x.com/realNikich)
- [Follow me on Bluesky](https://bsky.app/profile/realnikich.bsky.social)

This template wouldn't be possible without the offical [godot-cpp](https://github.com/godotengine/godot-cpp) repository as well as the [godot-cpp-template](https://github.com/godotengine/godot-cpp-template), so you can star them as well
