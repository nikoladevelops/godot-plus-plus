"""What is installed, what is missing, and how to get it (per OS and per target platform).

    python setup.py doctor                    # this machine: Python, SCons, git, compiler, godot-cpp, Godot
    python setup.py doctor --platform web     # + what a web build needs (Emscripten matching your Godot)
    python setup.py doctor --platform all     # every platform this machine could build for

Exit code 0 when this machine can build and test; 1 otherwise. SDKs that live in
the usual places are found even when their environment variable is not set
(Android SDK, emsdk); `python setup.py build` then uses them automatically.
"""

from __future__ import annotations

import argparse
import os
import platform
import re
import shutil
import subprocess
import sys
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent
GODOT_CPP = ROOT / "godot-cpp"

Which = Callable[[str], "str | None"]


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    detail: str  # what was found
    fix: str = ""  # what to do when not ok
    required: bool = True  # False = only some commands need it


# ---------------------------------------------------------------- per-OS install hints


def install_hint(package: str, system: str | None = None) -> str:
    """The install command for a tool on this OS ('' = no package manager line)."""
    system = system or platform.system()
    table: dict[str, dict[str, str]] = {
        "scons": {
            "Windows": "python -m pip install scons",
            "Darwin": "brew install scons   (or: python3 -m pip install scons)",
            "Linux": "sudo apt install scons | sudo dnf install scons | sudo pacman -S scons",
        },
        "git": {
            "Windows": "winget install Git.Git",
            "Darwin": "xcode-select --install   (or: brew install git)",
            "Linux": "sudo apt install git | sudo dnf install git | sudo pacman -S git",
        },
        "compiler": {
            "Windows": "winget install Microsoft.VisualStudio.2022.BuildTools, then add the workload "
            "'Desktop development with C++' in the Visual Studio Installer",
            "Darwin": "xcode-select --install",
            "Linux": "sudo apt install build-essential | sudo dnf install gcc-c++ | sudo pacman -S base-devel",
        },
        "clang-format": {
            "Windows": "python -m pip install clang-format",
            "Darwin": "brew install clang-format   (or: python3 -m pip install clang-format)",
            "Linux": "python3 -m pip install --user clang-format   (or your distro's clang package)",
        },
        "debugger": {
            "Windows": "the Visual Studio debugger comes with Visual Studio / the C/C++ VS Code extension",
            "Darwin": "lldb comes with xcode-select --install",
            "Linux": "sudo apt install gdb | sudo dnf install gdb | sudo pacman -S gdb",
        },
        "mingw": {
            "Linux": "sudo apt install g++-mingw-w64-x86-64 | sudo dnf install mingw64-gcc-c++ | "
            "sudo pacman -S mingw-w64-gcc",
            "Darwin": "brew install mingw-w64",
        },
    }
    return table.get(package, {}).get(system, "")


# ---------------------------------------------------------------- SDK discovery


def android_ndk_version(godot_version: str | None = None) -> str | None:
    """The NDK the plugin builds with: Godot's own for that version (the android_ndk column of
    tools/godot_versions.py; default the configured Godot), else godot-cpp's default."""
    from tools.godot_versions import configured_godot, row_for

    row = row_for(godot_version if godot_version is not None else configured_godot())
    return row.android_ndk if row else godot_cpp_ndk_version()


def godot_cpp_ndk_version(godot_cpp: Path = GODOT_CPP) -> str | None:
    """The NDK version godot-cpp builds with by default (tools/android.py ndk_version)."""
    try:
        text = (godot_cpp / "tools" / "android.py").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'"ndk_version",\s*"[^"]*",\s*"([0-9.]+)"', text)
    return m.group(1) if m else None


def android_sdk_candidates(env: Mapping[str, str], home: Path, system: str) -> list[Path]:
    found = [env.get("ANDROID_HOME", ""), env.get("ANDROID_SDK_ROOT", "")]
    if system == "Windows":
        found.append(str(Path(env.get("LOCALAPPDATA", str(home / "AppData" / "Local"))) / "Android" / "Sdk"))
    elif system == "Darwin":
        found.append(str(home / "Library" / "Android" / "sdk"))
    else:
        found += [str(home / "Android" / "Sdk"), "/opt/android-sdk", "/usr/lib/android-sdk"]
    return [Path(p) for p in dict.fromkeys(found) if p]


def find_android_sdk(env: Mapping[str, str], home: Path, system: str) -> Path | None:
    for path in android_sdk_candidates(env, home, system):
        if (path / "platform-tools").is_dir() or (path / "ndk").is_dir() or (path / "cmdline-tools").is_dir():
            return path
    return None


def check_android(env: Mapping[str, str], home: Path, system: str, godot_version: str | None = None) -> Check:
    ndk = android_ndk_version(godot_version) or "<see tools/godot_versions.py>"
    sdk = find_android_sdk(env, home, system)
    sdkmanager = f'sdkmanager --install "ndk;{ndk}"   (Android Studio: Settings > Android SDK > SDK Tools > NDK)'
    if sdk is None:
        return Check(
            "Android SDK + NDK",
            False,
            "no Android SDK found (ANDROID_HOME, ANDROID_SDK_ROOT and the default folders)",
            "Install Android Studio (https://developer.android.com/studio) or the command-line tools, then "
            f"{sdkmanager}. Set ANDROID_HOME to the SDK folder if it is not in the default place.",
            required=False,
        )
    if not (sdk / "ndk" / ndk).is_dir():
        have = sorted(p.name for p in (sdk / "ndk").iterdir()) if (sdk / "ndk").is_dir() else []
        return Check(
            "Android SDK + NDK",
            False,
            f"SDK at {sdk}, but NDK {ndk} (the one your Godot's Android templates use) is missing; installed: "
            f"{', '.join(have) or 'none'}",
            sdkmanager,
            required=False,
        )
    set_by_env = env.get("ANDROID_HOME") == str(sdk) or env.get("ANDROID_SDK_ROOT") == str(sdk)
    note = "" if set_by_env else " (ANDROID_HOME is not set: python setup.py build sets it for you)"
    return Check("Android SDK + NDK", True, f"SDK {sdk}, NDK {ndk}{note}", required=False)


def emsdk_candidates(env: Mapping[str, str], home: Path, system: str) -> list[Path]:
    found = [env.get("EMSDK", ""), str(home / "emsdk"), str(home / ".emsdk"), str(home / "Coding" / "emsdk")]
    found += ["C:\\emsdk"] if system == "Windows" else ["/opt/emsdk", "/usr/lib/emsdk"]
    return [Path(p) for p in dict.fromkeys(found) if p]


def emsdk_version(emsdk: Path) -> str | None:
    """The Emscripten version emsdk has active (upstream/emscripten/emscripten-version.txt)."""
    try:
        return (emsdk / "upstream" / "emscripten" / "emscripten-version.txt").read_text().strip().strip('"')
    except OSError:
        return None


def find_emsdk(env: Mapping[str, str], home: Path, system: str) -> Path | None:
    for path in emsdk_candidates(env, home, system):
        if (path / "upstream" / "emscripten").is_dir():
            return path
    return None


def check_web(godot_version: str, have_emcc: str | None, env: Mapping[str, str], home: Path, system: str) -> Check:
    from tools.build import required_emscripten

    want = required_emscripten(godot_version)
    want_text = want or "the version Godot's web templates use"
    install = (
        "git clone https://github.com/emscripten-core/emsdk.git ~/emsdk && cd ~/emsdk && "
        f"./emsdk install {want or '<version>'} && ./emsdk activate {want or '<version>'}"
        + ("   (Windows: emsdk.bat)" if system == "Windows" else "")
    )
    if have_emcc:
        if want and have_emcc != want:
            return Check(
                "Emscripten (web)",
                False,
                f"emcc {have_emcc} on PATH, Godot {godot_version} needs {want}",
                f"cd <emsdk> && ./emsdk install {want} && ./emsdk activate {want}",
                required=False,
            )
        return Check("Emscripten (web)", True, f"emcc {have_emcc} on PATH", required=False)
    emsdk = find_emsdk(env, home, system)
    if emsdk is not None:
        active = emsdk_version(emsdk)
        if want and active != want:
            return Check(
                "Emscripten (web)",
                False,
                f"emsdk at {emsdk} has {active or 'no version'} active, Godot {godot_version} needs {want}",
                f"cd {emsdk} && ./emsdk install {want} && ./emsdk activate {want}",
                required=False,
            )
        return Check(
            "Emscripten (web)",
            True,
            f"emsdk {active} at {emsdk} (not on PATH: python setup.py build uses it for you)",
            required=False,
        )
    return Check(
        "Emscripten (web)", False, f"not found (Godot {godot_version} needs {want_text})", install, required=False
    )


def emsdk_environment(emsdk: Path, env: Mapping[str, str]) -> dict[str, str]:
    """The variables emsdk_env sets that a build needs: emcc on PATH and EMSDK."""
    out = dict(env)
    out["EMSDK"] = str(emsdk)
    out["PATH"] = os.pathsep.join([str(emsdk), str(emsdk / "upstream" / "emscripten"), env.get("PATH", "")])
    return out


# ---------------------------------------------------------------- host checks


def _version_of(cmd: list[str]) -> str:
    try:
        out = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return ""
    m = re.search(r"\d+(\.\d+)+", out.stdout + out.stderr)
    return m.group(0) if m else ""


def check_compiler(system: str, which: Which) -> Check:
    if system == "Windows":
        vswhere = (
            Path(os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"))
            / "Microsoft Visual Studio"
            / "Installer"
            / "vswhere.exe"
        )
        if which("cl"):
            return Check("C++ compiler", True, "MSVC (cl on PATH)")
        if vswhere.exists():
            return Check("C++ compiler", True, "Visual Studio found (SCons finds MSVC itself)")
        if which("g++"):
            return Check("C++ compiler", True, "MinGW g++ (no LTO; MSVC recommended)")
        return Check("C++ compiler", False, "no MSVC or MinGW", install_hint("compiler", system))
    for name in ("g++", "clang++"):
        path = which(name)
        if path:
            return Check("C++ compiler", True, f"{name} {_version_of([path, '--version'])}".strip())
    return Check("C++ compiler", False, "no g++ or clang++", install_hint("compiler", system))


def host_checks(system: str, which: Which, godot: str | None, godot_version: str) -> list[Check]:
    import importlib.util

    checks = [
        Check(
            "Python 3.10+",
            sys.version_info >= (3, 10),
            platform.python_version(),
            "https://www.python.org/downloads/ (Windows: tick 'Add Python to PATH')",
        )
    ]
    scons = which("scons") or (importlib.util.find_spec("SCons") and "python module")
    checks.append(Check("SCons", bool(scons), str(scons or "not found"), install_hint("scons", system)))
    checks.append(Check("git", bool(which("git")), which("git") or "not found", install_hint("git", system)))
    checks.append(check_compiler(system, which))
    initialized = (GODOT_CPP / "SConstruct").is_file()
    checks.append(
        Check(
            "godot-cpp submodule",
            initialized,
            "initialized" if initialized else "empty",
            "git submodule update --init --recursive",
        )
    )
    checks.append(
        Check(
            "Godot editor",
            bool(godot),
            f"{godot} ({godot_version})" if godot else "not found",
            "Download Godot (https://godotengine.org/download), then python setup.py > [1] > "
            "Select Godot Engine Executable Path, or set GODOT_BIN, or put godot on PATH",
        )
    )
    fmt = which("clang-format")
    checks.append(
        Check(
            "clang-format (format / check)",
            bool(fmt),
            fmt or "not found",
            install_hint("clang-format", system),
            required=False,
        )
    )
    debugger = which("gdb") or which("lldb") or (system == "Windows" and "Visual Studio debugger") or None
    checks.append(
        Check(
            "debugger", bool(debugger), str(debugger or "not found"), install_hint("debugger", system), required=False
        )
    )
    from tools.link_godot import link_path

    linked = link_path().exists()
    checks.append(
        Check(
            "Godot linked for editor debuggers",
            linked,
            str(link_path()) if linked else "not linked",
            "python setup.py link-godot",
            required=False,
        )
    )
    return checks


def platform_check(
    target: str, system: str, which: Which, env: Mapping[str, str], home: Path, godot_version: str
) -> Check:
    if target == "web":
        from tools.build import installed_emscripten

        return check_web(godot_version, installed_emscripten(), env, home, system)
    if target == "android":
        return check_android(env, home, system, godot_version)
    if target in ("macos", "ios"):
        if system == "Darwin":
            ok = bool(which("xcrun"))
            return Check(
                f"{target} toolchain",
                ok,
                "Xcode" if ok else "no Xcode",
                "xcode-select --install"
                + (" and install Xcode from the App Store (iOS SDK)" if target == "ios" else ""),
                required=False,
            )
        if env.get("OSXCROSS_ROOT"):
            return Check(f"{target} toolchain", True, f"osxcross at {env['OSXCROSS_ROOT']}", required=False)
        return Check(
            f"{target} toolchain",
            False,
            "needs a Mac (Xcode) or osxcross",
            "Build on a Mac, or run the GitHub workflow build-plugin.yml (it builds macOS and iOS for you)",
            required=False,
        )
    if target == "windows":
        if system == "Windows":
            return check_compiler(system, which)
        ok = bool(which("x86_64-w64-mingw32-g++"))
        return Check(
            "windows toolchain",
            ok,
            "MinGW-w64" if ok else "no MinGW-w64 (cross compiler)",
            install_hint("mingw", system) + "   (or build on Windows with MSVC)",
            required=False,
        )
    if target == "linux":
        if system == "Linux":
            return check_compiler(system, which)
        return Check(
            "linux toolchain",
            False,
            "Linux builds need Linux (a VM, WSL, or the GitHub workflow)",
            "Windows: build inside WSL (wsl --install, then the Linux steps of the README)",
            required=False,
        )
    return Check(target, False, "unknown platform", required=False)


PLATFORMS = ("linux", "windows", "macos", "ios", "android", "web")


def render(checks: list[Check]) -> str:
    lines: list[str] = []
    for c in checks:
        mark = "ok " if c.ok else ("MISSING" if c.required else "missing (optional)")
        lines.append(f"  [{mark}] {c.name}: {c.detail}")
        if not c.ok and c.fix:
            lines.append(f"           fix: {c.fix}")
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py doctor", description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("--platform", choices=(*PLATFORMS, "all"), help="also check what building for it needs")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    from tools.config_manager import config
    from tools.easy_setup import choose_godot

    system = platform.system()
    picked = choose_godot(None)
    godot, version = (picked[0], f"{picked[1][0]}.{picked[1][1]}") if picked else (None, config.getGodotVersion())
    checks = host_checks(system, shutil.which, godot, version)
    print(f"This machine ({system} {platform.machine()}):")
    print(render(checks))
    targets = PLATFORMS if args.platform == "all" else ((args.platform,) if args.platform else ())
    if targets:
        print("\nTarget platforms:")
        print(render([platform_check(t, system, shutil.which, os.environ, Path.home(), version) for t in targets]))
    blocking = [c for c in checks if c.required and not c.ok]
    print("\nReady to build and test." if not blocking else f"\n{len(blocking)} required item(s) missing (see fix:).")
    return 0 if not blocking else 1


if __name__ == "__main__":
    sys.exit(main())
