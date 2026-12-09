"""Runs SCons + tool scripts (live output, timeouts, exit codes). Run: imported by tools."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import IO, Literal

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.config_manager import config
from tools.paths import PROJECT_ROOT, TOOLS_DIR
from tools.file_utils import is_non_interactive  # noqa: F401 - re-exported for tools

BuildTarget = Literal["template_debug", "template_release"]


def build_stamp_path() -> Path:
    """Written only after a SUCCESSFUL build, next to the installed library.
    tools/run_tests.py refuses to run while any source is newer than it, so a
    failed build is never tested against the previous library (objects that
    compiled before the error would otherwise look up to date)."""
    from tools.paths import get_plugin_dir

    return get_plugin_dir() / "bin" / ".build_stamp"


def write_build_stamp(target: str) -> None:
    """Also writes .build_stamp.<target>: a library SCons restores from its cache
    keeps the cache's old file time, so the stamp, not the library, says when the
    last successful build of that target happened."""
    stamp = build_stamp_path()
    from tools.paths import get_plugin_dir

    if not (get_plugin_dir().parent.parent / "project.godot").is_file():
        return  # no project to install into (SConstruct said so): nothing to test, no stray folders
    try:
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.write_text(target + "\n", encoding="utf-8")
        stamp.with_name(f"{stamp.name}.{target}").write_text(target + "\n", encoding="utf-8")
    except OSError as e:
        print(f"Warning: could not write the build stamp {stamp}: {e}", file=sys.stderr)


def _resolve_scons_command() -> list[str]:
    """Find the scons binary, or fall back to python -m scons if it's not on PATH.
    GODOTPP_SCONS overrides it with a command line (a wrapper, or the tool tests' fake)."""
    override = os.environ.get("GODOTPP_SCONS", "").strip()
    if override:
        import shlex

        if os.name != "nt":
            return shlex.split(override)
        # Windows paths keep their backslashes (non-POSIX split), quotes are dropped.
        return [part.strip('"') for part in shlex.split(override, posix=False)]
    scons_exe = shutil.which("scons")
    if scons_exe:
        # Windows pip creates scons.bat/.cmd which needs a shell, so use -m instead.
        # Also handles .cmd/.exe wrappers.
        lowered = scons_exe.lower()
        if lowered.endswith((".bat", ".cmd")):
            return [sys.executable, "-m", "scons"]
        return [scons_exe]
    return [sys.executable, "-m", "scons"]


def pause(msg: str = "Press Enter to continue...") -> None:
    """Pause until the user hits Enter. Handles pipes and Ctrl+C quietly."""
    from tools.file_utils import safe_input

    _ = safe_input(msg)  # None at once without a terminal; a scripted line otherwise


def clear_screen() -> None:
    """Clear the screen. Does nothing if it fails, so the menu never crashes."""
    from tools.file_utils import is_scripted

    if is_non_interactive() or is_scripted():
        return  # an agent, CI or scripted log keeps its earlier output
    try:
        if os.name == "nt":
            import platform as _platform

            # Skip cls when the platform check says otherwise.
            if _platform.system() != "Windows":
                return
            _ = subprocess.run("cls", shell=True, check=False)  # noqa: S602
        else:
            if shutil.which("clear"):
                _ = subprocess.run(["clear"], check=False)
            else:
                # No clear command, use ANSI sequence
                _ = sys.stdout.write("\033[2J\033[H")
                _ = sys.stdout.flush()
    except (OSError, RuntimeError, subprocess.SubprocessError) as exc:
        _ = exc
        pass


def _stream_popen(args: list[str], cwd: str, timeout: int | None = None) -> tuple[int, str, str]:
    """Run a command, print its output live, and return the result.

    Deadlock-free: drains BOTH stdout and stderr on background threads
    (previous readline-only-stdout version could hang on large stderr).
    UTF-8 with replace so Windows cp1252 never raises UnicodeDecodeError.
    Optional timeout (seconds) kills hung compilers instead of blocking forever.
    """
    import queue
    import threading
    import time

    process = subprocess.Popen(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=cwd,
    )
    stdout_lines: list[str] = []
    stderr_lines: list[str] = []
    q: queue.Queue[tuple[str, str | None]] = queue.Queue()

    def _reader(stream: IO[str] | None, tag: str) -> None:
        try:
            assert stream is not None
            for line in iter(stream.readline, ""):
                q.put((tag, line))
        finally:
            q.put((tag, None))
            try:
                if stream is not None:
                    stream.close()
            except (OSError, ValueError):
                pass

    threads = []
    if process.stdout is not None:
        t = threading.Thread(target=_reader, args=(process.stdout, "out"), daemon=True)
        t.start()
        threads.append(t)
    if process.stderr is not None:
        t = threading.Thread(target=_reader, args=(process.stderr, "err"), daemon=True)
        t.start()
        threads.append(t)

    done = {"out": False, "err": False}
    # If a pipe is missing, mark it done immediately.
    if process.stdout is None:
        done["out"] = True
    if process.stderr is None:
        done["err"] = True

    start = time.monotonic()
    dead_cycles = 0
    while not all(done.values()):
        if timeout is not None and (time.monotonic() - start) > timeout:
            try:
                process.kill()
            except OSError:
                pass
            raise subprocess.TimeoutExpired(args, timeout)
        try:
            tag, line = q.get(timeout=1)
            dead_cycles = 0
        except queue.Empty:
            if process.poll() is not None and q.empty():
                # Process is dead but a reader still hasn't sent its sentinel:
                # either output is still flushing (queue refills) or a pipe is
                # held open by a grandchild (sentinel never comes). After a
                # grace period, stop waiting rather than spinning forever.
                dead_cycles += 1
                if dead_cycles >= 5:
                    break
            continue
        if line is None:
            done[tag] = True
            continue
        if tag == "out":
            print(line, end="")
            stdout_lines.append(line)
        else:
            # Mirror stderr live too (previously swallowed until failure).
            print(line, end="", file=sys.stderr)
            stderr_lines.append(line)

    for t in threads:
        t.join(timeout=5)
    returncode = process.wait()
    return returncode or 0, "".join(stdout_lines), "".join(stderr_lines)


def run_tool_script(script_filename: str, args: list[str] | None = None) -> int:
    """Run one of the tool scripts in tools/ (with optional arguments). Returns exit code (0=ok)."""
    script_path = TOOLS_DIR / script_filename
    if not script_path.is_file():
        print(f"Error: tool script not found: {script_path}", file=sys.stderr)
        pause()
        return 1
    try:
        result = subprocess.run(
            [sys.executable, str(script_path), *(args or [])],
            check=False,
            cwd=str(PROJECT_ROOT),
        )
    except (OSError, subprocess.SubprocessError) as e:
        print(f"Error: could not launch tool '{script_filename}': {e}", file=sys.stderr)
        pause()
        return 1

    if result.returncode != 0:
        print(f"Tool '{script_filename}' exited with code {result.returncode}.", file=sys.stderr)
        pause()
    return result.returncode


# godot-cpp generates its bindings into ONE folder (godot-cpp/gen) with the
# type sizes of the target's pointer width and float precision, and does not
# regenerate them when only those change: a 64-bit build after a web (wasm32)
# build compiled against 32-bit sizes and crashed Godot on load (StringName
# size 4 instead of 8, in StringName::init_bindings). The key of the last
# generation is kept here; a build that needs another one regenerates.
BINDINGS_KEY_FILE = PROJECT_ROOT / "godot-cpp" / "gen" / ".godotpp_bindings_key"


def bindings_key(platform: str, arch: str | None, precision: str = "single") -> str:
    """'32-single' / '64-single' / ...: what the generated bindings depend on."""
    if arch is None:
        arch = "wasm32" if platform == "web" else "64-bit default"
    bits = "32" if "32" in arch else "64"
    return f"{bits}-{precision}"


def bindings_need_regeneration(key: str) -> bool:
    try:
        return BINDINGS_KEY_FILE.read_text(encoding="utf-8").strip() != key
    except OSError:
        return True  # unknown generation: regenerating is always safe


def host_platform() -> str:
    """The godot-cpp platform name of this machine (linux, windows, macos)."""
    if sys.platform.startswith("win"):
        return "windows"
    if sys.platform == "darwin":
        return "macos"
    return "linux"


def run_scons_build(
    target: BuildTarget,
    *,
    timeout: int | None = None,
    platform: str | None = None,
    arch: str | None = None,
    threads: str | None = None,
    debug_symbols: str | None = None,
    lto: str | None = None,
) -> int:
    """Build the GDExtension with SCons. Returns the exit code.

    With no overrides it builds for this machine with the settings of
    tools/config.json (what build-debug / build-release do). The keyword
    arguments override one setting for this build only (tools/build.py).
    """
    godot_version = config.getGodotVersion()
    debug_symbols = debug_symbols or config.getDebugSymbols()

    # Only apply LTO for template_release builds.
    # Debug builds MUST use lto=none for fast compilation and debugging.
    if target == "template_debug":
        lto_mode = "none"
    else:
        lto_mode = lto or config.getLtoMode()
    cross = platform is not None and platform != host_platform()

    if not godot_version:
        print("Error: No Godot version set in config.json.")
        print("Please set a target version via Godot Engine & Version Settings.")
        pause("\nPress Enter to continue...")
        sys.exit(1)

    scons_base = _resolve_scons_command()
    scons_args = scons_base + [
        f"target={target}",
        "compiledb=yes",
        f"api_version={godot_version}",
        f"lto={lto_mode}",
        f"debug_symbols={debug_symbols}",
    ]
    key = bindings_key(platform or host_platform(), arch)
    if bindings_need_regeneration(key):
        print(f"Regenerating the godot-cpp bindings for a {key} build (the last ones were for another target).")
        scons_args.append("generate_bindings=yes")
    if platform:
        scons_args.append(f"platform={platform}")
    if arch:
        scons_args.append(f"arch={arch}")
    if threads:
        scons_args.append(f"threads={threads}")
    if platform == "android":
        # The NDK of Godot's own Android templates for the target version (tools/godot_versions.py).
        from tools.godot_versions import row_for

        row = row_for(godot_version)
        if row is not None:
            scons_args.append(f"ndk_version={row.android_ndk}")

    mode_label = "Debug" if target == "template_debug" else "Release"

    print(f"Starting {mode_label} compilation targeting Godot API version {godot_version}...")
    print(f"Debug Symbols: {debug_symbols.upper()}")
    if target == "template_debug" and config.getLtoMode() != "none":
        print("Note: LTO is automatically disabled for Debug builds to ensure fast compilation.")
    else:
        print(f"LTO Optimization Mode: {lto_mode}")

    from tools.file_utils import quote_cmd

    print(f"Executing: {quote_cmd(scons_args)}\n" + "-" * 50 + "\n")

    try:
        returncode, _, stderr = _stream_popen(scons_args, str(PROJECT_ROOT), timeout=timeout)
        if returncode == 0:
            try:
                BINDINGS_KEY_FILE.parent.mkdir(parents=True, exist_ok=True)
                BINDINGS_KEY_FILE.write_text(key + "\n", encoding="utf-8")
            except OSError as e:
                print(f"Warning: could not record the bindings key: {e}", file=sys.stderr)
        if returncode == 0 and not cross:
            # The stamp says "the library the tests load is current": only a
            # build for this machine is that library.
            write_build_stamp(target)
        if returncode == 0:
            print("\n" + "=" * 50)
            print(f"Compilation finished successfully ({mode_label} Build).")
            print(f"Target API: Godot {godot_version} | LTO: {lto_mode} | Debug Symbols: {debug_symbols}")
            print(f"A {mode_label.lower()} build was added to the bin/ folder.")
            print("The compile_commands.json file was also updated for IDE IntelliSense support.")
            # Keep every extra project (a game, a demo) on this build too.
            from tools.sync_project_folders import sync_extra_project_folders

            sync_extra_project_folders()
        else:
            print("\n" + "=" * 50, file=sys.stderr)
            print(f"Compilation FAILED ({mode_label} Build):", file=sys.stderr)
            print(  # noqa: E501
                stderr.strip() or "Unknown error occurred. Check output above for compiler messages.",
                file=sys.stderr,
            )
            hint = build_profile_hint(stderr, config.getSelectedBuildProfile())
            if hint:
                print(f"\nHint: {hint}", file=sys.stderr)
    except FileNotFoundError:
        print(  # noqa: E501
            "Error: 'scons' command not found. Make sure SCons is installed and available in your PATH.",
            file=sys.stderr,
        )
        print("Try: python -m pip install scons", file=sys.stderr)
        pause("\nPress Enter to continue...")
        return 127
    except subprocess.TimeoutExpired:
        # Before SubprocessError: TimeoutExpired is a subclass of it.
        print(f"Error: build timed out after {timeout}s (hung compiler?).", file=sys.stderr)
        pause("\nPress Enter to continue...")
        return 124
    except (subprocess.SubprocessError, OSError) as e:
        print(f"An unexpected execution error occurred: {e}", file=sys.stderr)
        pause("\nPress Enter to continue...")
        return 1

    pause("\nPress Enter to continue...")
    return returncode


def build_profile_hint(output: str, profile: str) -> str | None:
    """Why a missing godot_cpp/classes/<x>.hpp is the build profile's doing, or None.

    A build profile leaves out every Godot class it does not list, so code that starts
    using a new class fails with "No such file" for a header that is part of Godot."""
    if not profile or profile == "none":
        return None
    missing = sorted(set(re.findall(r"godot_cpp/classes/([a-z0-9_]+)\.hpp: No such file", output)))
    missing += sorted(set(re.findall(r"'godot_cpp/classes/([a-z0-9_]+)\.hpp' file not found", output)))
    missing += sorted(set(re.findall(r"godot_cpp/classes/([a-z0-9_]+)\.hpp': No such file", output)))
    if not missing:
        return None
    names = ", ".join(f"godot_cpp/classes/{m}.hpp" for m in dict.fromkeys(missing))
    return (
        f"{names}: your build profile '{profile}' leaves this Godot class out. Regenerate the profile "
        "(python setup.py > Build profile, let it detect your classes) or select None (the whole API)."
    )


def run_scons_clean(quiet: bool = False) -> int:
    """Run scons -c to clean build files (quiet: no line per removed file). Returns exit code."""

    scons_args = _resolve_scons_command() + ["-c", *(["-s"] if quiet else [])]

    print("Starting SCons clean process")
    from tools.file_utils import quote_cmd as _quote

    print(f"Executing: {_quote(scons_args)}\n" + "-" * 50 + "\n")

    try:
        returncode, _, stderr = _stream_popen(scons_args, str(PROJECT_ROOT))
        if returncode == 0:
            print("\n" + "=" * 50)
            print("SCons clean finished successfully.")
            print("All built targets and generated artifacts mapped by SCons have been cleared.")
        else:
            print("\n" + "=" * 50, file=sys.stderr)
            print("SCons clean FAILED:", file=sys.stderr)
            print(stderr.strip() or "(the reason is in the output above)", file=sys.stderr)
    except FileNotFoundError:
        print(  # noqa: E501
            "Error: 'scons' command not found. Make sure SCons is installed and available in your PATH.",
            file=sys.stderr,
        )
        print("Try: python -m pip install scons", file=sys.stderr)
        return 127
    except (subprocess.SubprocessError, OSError) as e:
        print(f"An unexpected execution error occurred: {e}", file=sys.stderr)
        return 1
    return returncode
