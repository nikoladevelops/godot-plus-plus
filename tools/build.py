"""Builds the extension for any platform, architecture and target.

    python setup.py build                                  # debug build for this machine
    python setup.py build --release                        # release build (LTO per config)
    python setup.py build --debug-symbols                  # debug build a debugger can step through
    python setup.py build --platform web                   # web (needs Emscripten, see below)
    python setup.py build --platform web --threads no      # web export with "Thread Support" off
    python setup.py build --platform android --arch arm64  # needs ANDROID_HOME + the NDK
    python setup.py build --platform windows --arch x86_64 # from Windows (MSVC), or Linux/macOS with MinGW

Web builds must use the SAME Emscripten version as Godot's web export
templates (the extension is a side module of Godot's main module): this tool
checks `emcc --version` against the version your target Godot uses and tells
you what to install when it does not match.

Run: python tools/build.py --help
"""

from __future__ import annotations

import argparse
import os
import platform as pf
import re
import shutil
import subprocess
import sys
from collections.abc import MutableMapping
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.config_manager import config
from tools.scons_helpers import host_platform, run_scons_build

PLATFORMS = ("linux", "windows", "macos", "android", "ios", "web")
ARCHS = ("x86_32", "x86_64", "arm32", "arm64", "universal", "wasm32")

# Emscripten version of Godot's OFFICIAL web export templates, per Godot minor
# version: `EMSCRIPTEN_VERSION` in godotengine/build-containers Dockerfile.web on
# the branch of that version (`main` for the version in development). Unchanged
# through every patch release of a branch (checked up to 4.5.2 / 4.6.3 / 4.7.2 and
# 4.8-rc2, 2026-12-07). Not godotengine/godot's web_builds.yml EM_VERSION: that is
# Godot's own CI (4.0.11 for 4.5-4.7), not what the shipped templates are built with.
# Add a row when a new Godot ships.
EMSCRIPTEN_FOR_GODOT: dict[str, str] = {
    "4.5": "4.0.10",
    "4.6": "4.0.20",
    "4.7": "4.0.20",
    "4.8": "6.0.12",
}


def required_emscripten(godot_version: str) -> str | None:
    """The Emscripten version Godot `major.minor` builds its web templates with."""
    m = re.match(r"(\d+)\.(\d+)", godot_version or "")
    return EMSCRIPTEN_FOR_GODOT.get(f"{m.group(1)}.{m.group(2)}") if m else None


def installed_emscripten() -> str | None:
    """`emcc --version` of the active Emscripten, or None when emcc is not on PATH."""
    emcc = shutil.which("emcc") or shutil.which("emcc.bat")
    if not emcc:
        return None
    try:
        out = subprocess.run([emcc, "--version"], capture_output=True, text=True, timeout=120).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r"\b(\d+\.\d+\.\d+)\b", out)
    return m.group(1) if m else None


def web_toolchain_problem(godot_version: str) -> str | None:
    """None when the active Emscripten matches Godot's, else what to do."""
    want = required_emscripten(godot_version)
    have = installed_emscripten()
    install = (
        "Install it with emsdk (https://emscripten.org/docs/getting_started/downloads.html):\n"
        "    git clone https://github.com/emscripten-core/emsdk.git && cd emsdk\n"
        f"    ./emsdk install {want or '<version>'} && ./emsdk activate {want or '<version>'}\n"
        "    source ./emsdk_env.sh        (Windows: emsdk_env.bat)\n"
        "then run this command again from that terminal."
    )
    if have is None:
        return f"Emscripten (emcc) is not on PATH. Godot {godot_version} web exports need Emscripten {want}.\n{install}"
    if want and have != want:
        return (
            f"emcc is Emscripten {have}, but Godot {godot_version}'s web export templates use {want}: a side "
            f"module built with another version may fail to load in the browser.\n{install}"
        )
    return None


def use_found_sdks(platform: str, env: MutableMapping[str, str]) -> list[str]:
    """Points the build at an SDK found in its usual place when its variable is
    not set (Android SDK -> ANDROID_HOME, emsdk -> PATH + EMSDK). Returns what it did."""
    from tools.doctor import emsdk_environment, emsdk_version, find_android_sdk, find_emsdk

    system, home = pf.system(), Path.home()
    done: list[str] = []
    if platform == "android" and not env.get("ANDROID_HOME"):
        sdk = find_android_sdk(env, home, system)
        if sdk is not None:
            env["ANDROID_HOME"] = str(sdk)
            done.append(f"Using the Android SDK at {sdk} (ANDROID_HOME was not set).")
    if platform == "web" and installed_emscripten() is None:
        emsdk = find_emsdk(env, home, system)
        if emsdk is not None:
            env.update(emsdk_environment(emsdk, env))
            done.append(f"Using emsdk at {emsdk} (Emscripten {emsdk_version(emsdk)}; emcc was not on PATH).")
    return done


def toolchain_problem(platform: str) -> str | None:
    """None when this machine can build `platform`, else what is missing and how to get it."""
    from tools.doctor import platform_check

    check = platform_check(platform, pf.system(), shutil.which, os.environ, Path.home(), config.getGodotVersion())
    if check.ok:
        return None
    return (
        f"Cannot build for {platform} here: {check.detail}.\nFix: {check.fix}\n"
        "(python setup.py doctor --platform all lists everything.)"
    )


def parse_args(argv: list[str]) -> argparse.Namespace:
    ap = argparse.ArgumentParser(
        prog="python setup.py build",
        description=__doc__.split("\n\n", 1)[0] if __doc__ else None,
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Defaults: this machine's platform, the debug target, settings from tools/config.json.",
    )
    ap.add_argument("--release", action="store_true", help="build template_release (default: template_debug)")
    ap.add_argument("--platform", choices=PLATFORMS, help="target platform (default: this machine)")
    ap.add_argument("--arch", choices=ARCHS, help="target architecture (default: godot-cpp's for the platform)")
    ap.add_argument("--threads", choices=("yes", "no"), help="web only: build for exports with Thread Support on/off")
    ap.add_argument(
        "--debug-symbols", action="store_true", help="keep debug symbols (attach gdb / lldb / Visual Studio)"
    )
    ap.add_argument("--lto", choices=("none", "auto", "thin", "full"), help="release only: override the LTO mode")
    ap.add_argument("--skip-toolchain-check", action="store_true", help="web: build even when emcc does not match")
    return ap.parse_args(argv)


def ask_interactively() -> list[str] | None:
    """The menu entry: ask what to build (None = cancelled)."""
    from tools.file_utils import safe_input

    host = host_platform()
    print("Build for which platform? " + ", ".join(PLATFORMS) + f" (Enter = {host})")
    answer = safe_input("> ")
    if answer is None or answer.strip().lower() == "q":
        return None
    platform = answer.strip().lower() or host
    if platform not in PLATFORMS:
        print(f"Unknown platform '{platform}'.")
        return None
    args = ["--platform", platform]
    if (safe_input("Release build? (y/N) ") or "").strip().lower() == "y":
        args.append("--release")
    elif (safe_input("Keep debug symbols for a debugger? (y/N) ") or "").strip().lower() == "y":
        args.append("--debug-symbols")
    if platform == "web":
        threads = (safe_input("Thread Support in your web export? (Y/n) ") or "").strip().lower()
        args += ["--threads", "no" if threads == "n" else "yes"]
    return args


def main(argv: list[str] | None = None) -> int:
    raw = sys.argv[1:] if argv is None else argv
    if not raw and argv is None:
        from tools.file_utils import is_non_interactive

        if not is_non_interactive():
            asked = ask_interactively()
            if asked is None:
                print("Cancelled.")
                return 0
            raw = asked
    args = parse_args(raw)
    platform = args.platform or host_platform()
    if args.threads and platform != "web":
        print("--threads only applies to web builds (other platforms always use threads).")
        return 2
    for line in use_found_sdks(platform, os.environ):
        print(line)
    if platform != host_platform() and platform != "web" and not args.skip_toolchain_check:
        problem = toolchain_problem(platform)
        if problem:
            print(problem)
            return 2
    if platform == "web" and not args.skip_toolchain_check:
        problem = web_toolchain_problem(config.getGodotVersion())
        if problem:
            print(problem)
            return 2
    return run_scons_build(
        "template_release" if args.release else "template_debug",
        platform=args.platform,
        arch=args.arch,
        threads=args.threads,
        debug_symbols="yes" if args.debug_symbols else None,
        lto=args.lto,
    )


if __name__ == "__main__":
    try:
        sys.exit(main())
    except KeyboardInterrupt:
        print("\nBuild cancelled by user.")
        sys.exit(130)
