"""Easy Setup: one command from a fresh clone to a tested first build.

    python setup.py easy-setup                      # asks only what it cannot find out
    python setup.py easy-setup --godot /path/to/godot
    python setup.py easy-setup --no-build           # configure only

What it does, step by step (each step says what it found):
  1. checks Python, SCons and a C++ compiler, with the exact install command
     for what is missing on your operating system;
  2. pins godot-cpp to its newest STABLE release (not the moving master);
  3. finds Godot ($GODOT_BIN, the selected path, PATH, the usual install
     folders) and remembers it;
  4. targets the newest Godot API godot-cpp knows that your Godot can load
     (an extension built for 4.7 loads in 4.7, 4.8, ...);
  5. uses the whole Godot API (no build profile: no class is ever "missing");
  6. links Godot for the editor debuggers (.godot-bin/);
  7. installs the GUT release that runs on your Godot (GUT follows Godot:
     tools/gut_versions.py), builds the debug library and runs the harness
     self-test and the test suites, so you know everything works before you
     write a line of C++.

A clone of an existing plugin (one already renamed) keeps what its repository
commits: the godot-cpp commit, the target Godot API and the build profile, so a
teammate builds exactly what CI builds. `--newest` retargets it on purpose.

The Custom Setup (menu) still lets you choose every step yourself.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.config_manager import config
from tools.file_utils import is_non_interactive, safe_input
from tools.paths import GDEXTENSION_APIS_PATH, PROJECT_ROOT, SUBMODULE_PATH


def step(n: int, text: str) -> None:
    print(f"\n[{n}/7] {text}")


# ---------------------------------------------------------------- 1. tools


def missing_tools() -> list[str]:
    """What is missing to build, each with the install command for this OS."""
    problems: list[str] = []
    if sys.version_info < (3, 10):
        problems.append(f"Python 3.10+ (this is {platform.python_version()}): install it from https://www.python.org")
    import importlib.util

    if importlib.util.find_spec("SCons") is None and not shutil.which("scons"):
        problems.append(f"SCons: {sys.executable} -m pip install scons")
    system = platform.system()
    if system == "Windows":
        vswhere = (
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "Microsoft Visual Studio"
            / "Installer"
            / "vswhere.exe"
        )
        if not shutil.which("cl") and not vswhere.exists():
            problems.append(
                "a C++ compiler: install Visual Studio Build Tools with the 'Desktop development with C++' workload "
                "(https://visualstudio.microsoft.com/downloads/)"
            )
    elif system == "Darwin":
        if not shutil.which("clang++"):
            problems.append("a C++ compiler: xcode-select --install")
    elif not (shutil.which("g++") or shutil.which("clang++")):
        problems.append(
            "a C++ compiler: sudo apt install build-essential (Debian/Ubuntu), sudo dnf install gcc-c++ (Fedora), "
            "sudo pacman -S base-devel (Arch)"
        )
    if not shutil.which("git"):
        problems.append("git: https://git-scm.com/downloads")
    return problems


# ---------------------------------------------------------------- 2. godot-cpp


def git(*args: str, cwd: Path = SUBMODULE_PATH, timeout: int = 300) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, timeout=timeout)


def newest_stable_tag(tags: list[str]) -> str | None:
    """'10.0.0-stable' out of `git tag` output (stable releases only, highest version)."""
    stable = []
    for tag in tags:
        m = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)-stable", tag.strip())
        if m:
            stable.append((tuple(int(x) for x in m.groups()), tag.strip()))
    return max(stable)[1] if stable else None


def pin_godot_cpp() -> str:
    if not (SUBMODULE_PATH / ".git").exists():
        r = git("submodule", "update", "--init", "--recursive", cwd=PROJECT_ROOT)
        if r.returncode != 0:
            return f"could not initialize the godot-cpp submodule: {r.stderr.strip()}"
    git("fetch", "--tags", "--quiet")
    tag = newest_stable_tag(git("tag").stdout.splitlines())
    if tag is None:
        return "no stable godot-cpp release found (offline?): kept the current version"
    current = git("describe", "--tags", "--exact-match").stdout.strip()
    if current == tag:
        return f"godot-cpp is on the newest stable release, {tag}"
    r = git("checkout", "--quiet", tag)
    if r.returncode != 0:
        return f"could not switch godot-cpp to {tag}: {r.stderr.strip()} (kept {current or 'the current commit'})"
    return f"godot-cpp switched to {tag} (was {current or 'a development commit'}): commit the godot-cpp change"


def use_committed_godot_cpp() -> str:
    """An existing plugin: the godot-cpp commit its repository records, never moved."""
    r = git("submodule", "update", "--init", "--recursive", "--", "godot-cpp", cwd=PROJECT_ROOT)
    if r.returncode != 0:
        return f"could not check out the godot-cpp submodule: {r.stderr.strip()}"
    tag = git("describe", "--tags", "--exact-match").stdout.strip()
    commit = git("rev-parse", "--short", "HEAD").stdout.strip()
    return f"godot-cpp {tag or commit}: the version this plugin's repository uses (--newest switches it)"


# ---------------------------------------------------------------- 3. Godot


def godot_candidates() -> list[str]:
    found = [os.environ.get("GODOT_BIN", ""), config.getGodotActivePath()]
    for name in ("godot", "godot4", "Godot", "godot.exe"):
        found.append(shutil.which(name) or "")
    if platform.system() == "Darwin":
        found += [
            "/Applications/Godot.app/Contents/MacOS/Godot",
            str(Path.home() / "Applications/Godot.app/Contents/MacOS/Godot"),
        ]
    elif platform.system() == "Windows":
        steam = (
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "Steam"
            / "steamapps"
            / "common"
            / "Godot Engine"
        )
        found += [str(p) for p in steam.glob("godot*.exe")] if steam.exists() else []
    return [p for p in dict.fromkeys(found) if p and Path(p).is_file()]


def godot_version(godot: str) -> tuple[int, int] | None:
    try:
        out = subprocess.run([godot, "--headless", "--version"], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"\b(\d+)\.(\d+)", out)
    return (int(m.group(1)), int(m.group(2))) if m else None


def choose_godot(explicit: str | None) -> tuple[str, tuple[int, int]] | None:
    for godot in ([explicit] if explicit else []) + godot_candidates():
        version = godot_version(godot)
        if version:
            return godot, version
    if is_non_interactive():
        return None
    while True:
        answer = safe_input("Godot was not found. Paste the path of your Godot editor executable (Enter to skip): ")
        if not answer or not answer.strip():
            return None
        path = answer.strip().strip('"').strip("'")
        version = godot_version(path)
        if version:
            return path, version
        print(f"'{path}' did not answer `--version` like a Godot editor; try again.")


# ---------------------------------------------------------------- 4. API version


def available_apis() -> dict[tuple[int, int], str]:
    """(major, minor) -> extension_api file name, from godot-cpp/gdextension/."""
    apis: dict[tuple[int, int], str] = {}
    for path in GDEXTENSION_APIS_PATH.glob("extension_api-*-*.json"):
        m = re.fullmatch(r"extension_api-(\d+)-(\d+)\.json", path.name)
        if m:
            apis[(int(m.group(1)), int(m.group(2)))] = path.name
    return apis


def choose_api(godot: tuple[int, int] | None, apis: dict[tuple[int, int], str]) -> tuple[int, int] | None:
    """The newest API the detected Godot can load (an older API loads in a newer Godot)."""
    if not apis:
        return None
    usable = [v for v in apis if godot is None or v <= godot]
    return max(usable) if usable else min(apis)


def target_for_existing(
    target: tuple[int, int] | None, godot: tuple[int, int] | None, apis: dict[tuple[int, int], str]
) -> tuple[tuple[int, int] | None, str, bool]:
    """(API to use, what to say, whether your Godot can load the plugin) for an existing
    plugin: its committed target stays, so a clone builds what the repository ships."""
    if target is None or target not in apis:
        api = choose_api(godot, apis)
        wanted = f"{target[0]}.{target[1]}" if target else "none"
        if api is None:
            return None, f"godot-cpp knows no Godot API (this plugin targets {wanted})", False
        return api, f"This plugin targets Godot {wanted}, an API godot-cpp does not have: using {api[0]}.{api[1]}", True
    t = f"{target[0]}.{target[1]}"
    if godot is not None and godot < target:
        return (
            target,
            f"This plugin targets Godot {t}, and your Godot {godot[0]}.{godot[1]} cannot load it: "
            f"install Godot {t} or newer (https://godotengine.org/download/archive/), then run Easy Setup again",
            False,
        )
    loads = f" (it loads in your Godot {godot[0]}.{godot[1]} too)" if godot is not None and godot > target else ""
    return target, f"Keeping this plugin's target, the Godot {t} API{loads}.", True


def apply_api(version: tuple[int, int], file_name: str) -> None:
    from tools.gdextension_file_helper import set_compatibility_minimum

    text = f"{version[0]}.{version[1]}"
    config.setGodotVersion(text)
    config.setExtensionApiPath(f"godot-cpp/gdextension/{file_name}")
    set_compatibility_minimum(text)


# ---------------------------------------------------------------- main


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py easy-setup", description=(__doc__ or "").split("\n\n", 1)[0])
    ap.add_argument("--godot", help="the Godot editor executable (default: found automatically)")
    ap.add_argument("--no-build", action="store_true", help="configure only, no build or tests")
    ap.add_argument(
        "--newest",
        action="store_true",
        help="an existing plugin too: newest stable godot-cpp, the newest API your Godot loads, no build profile",
    )
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    try:
        sys.stdout.reconfigure(line_buffering=True)  # type: ignore[attr-defined]  # steps print in order with tool output
    except (AttributeError, ValueError):
        pass
    print("=" * 70 + "\n Godot++ Easy Setup\n" + "=" * 70)

    step(1, "Build tools")
    problems = missing_tools()
    if problems:
        print("Missing:")
        for p in problems:
            print("  - " + p)
        print("Install them, open a NEW terminal, and run python setup.py easy-setup again.")
        return 1
    print("Python, SCons, git and a C++ compiler are installed.")

    existing = config.getPluginName() != "plugin_name" and not args.newest
    if existing:
        print(f"This is {config.getPluginName()}, an existing plugin: its repository's versions are kept.")

    step(2, "godot-cpp")
    print(use_committed_godot_cpp() if existing else pin_godot_cpp())

    step(3, "Godot editor")
    chosen = choose_godot(args.godot)
    godot_ver: tuple[int, int] | None = None
    if chosen is None:
        print("No Godot selected: building works, but tests, docs and the editor tools need one.")
        print("Later: python setup.py (Godot Engine & Version Settings > Select Godot Engine Executable Path).")
    else:
        godot, godot_ver = chosen
        config.addSavedGodotPath(godot, f"{godot_ver[0]}.{godot_ver[1]}")
        config.setGodotActivePath(godot)
        print(f"Using Godot {godot_ver[0]}.{godot_ver[1]}: {godot}")

    step(4, "Godot API version")
    apis = available_apis()
    godot_loads_it = True
    if existing:
        m = re.match(r"(\d+)\.(\d+)", config.getGodotVersion() or "")
        target = (int(m.group(1)), int(m.group(2))) if m else None
        api, message, godot_loads_it = target_for_existing(target, godot_ver, apis)
        if api is None:
            print(message)
            return 1
        apply_api(api, apis[api])
        print(message)
    else:
        api = choose_api(godot_ver, apis)
        if api is None:
            print("godot-cpp has no extension_api-*.json files: is the submodule complete?")
            return 1
        apply_api(api, apis[api])
        note = "."
        if godot_ver is not None and godot_ver > api:
            note = f" (the newest godot-cpp knows; it loads in your Godot {godot_ver[0]}.{godot_ver[1]} too)."
        print(f"Targeting the Godot {api[0]}.{api[1]} API{note}")

    step(5, "Build profile")
    if existing:
        print(f"Kept: {config.getSelectedBuildProfile() or 'none'} (python setup.py > [1] changes it).")
    else:
        config.setSelectedBuildProfile("none")
        config.setGodotProjectFolder("")
        print("The whole Godot API (no build profile); builds install into test_project/.")

    step(6, "Editor debuggers")
    if chosen is not None:
        from tools.link_godot import link_godot

        target, how = link_godot(chosen[0])
        print(f".godot-bin/ -> Godot ({how})." if target else how)
    else:
        print("Skipped (no Godot).")

    step(7, "First build and tests")
    if args.no_build:
        print("Skipped (--no-build). Next: python setup.py build-debug && python setup.py test")
        return 0
    from tools.scons_helpers import run_tool_script

    os.environ["GODOTPP_NONINTERACTIVE"] = "1"
    tests_run = chosen is not None and godot_loads_it
    if not godot_loads_it:
        print("Tests skipped: your Godot cannot load this plugin (see step 4).")
    if tests_run and godot_ver is not None:
        from tools.gut_versions import OLDEST_TESTED_GODOT, ensure_gut_for

        if godot_ver < OLDEST_TESTED_GODOT:
            tests_run = False
            print(
                f"Your Godot {godot_ver[0]}.{godot_ver[1]} builds and loads the plugin, but the test harness needs "
                f"Godot {OLDEST_TESTED_GODOT[0]}.{OLDEST_TESTED_GODOT[1]} or newer: the tests are skipped."
            )
        elif ensure_gut_for(f"{godot_ver[0]}.{godot_ver[1]}") != 0:
            print("\nStopped: the test framework (GUT) for your Godot could not be installed (see above).")
            return 1
    for script, script_args in (
        ("compile_debug_build.py", []),
        ("run_tests.py", ["--self-test"]),
        ("run_tests.py", []),
    ):
        if script == "run_tests.py" and not tests_run:
            print("Tests skipped (no Godot)." if chosen is None else "Tests skipped.")
            break
        if run_tool_script(script, script_args) != 0:
            print(f"\nStopped at {script}: fix the error above, then run python setup.py easy-setup again.")
            return 1
    print("\n" + "=" * 70)
    ready = "builds and its tests pass." if tests_run else "builds (tests not run: see above)."
    print(f" Ready. Your extension {ready}")
    if config.getPluginName() == "plugin_name":
        print(" Next: name your plugin (python setup.py rename my_plugin), then")
    else:
        print(f" Your plugin: {config.getPluginName()}. Next:")
    print(" write C++ in src/, tests in test_project/tests/, and run python setup.py check.")
    print("=" * 70)
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nEasy Setup cancelled.")
        sys.exit(130)
