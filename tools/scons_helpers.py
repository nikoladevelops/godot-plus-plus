"""Runs SCons + tool scripts (live output, timeouts, exit codes). Run: imported by tools."""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Literal

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.config_manager import config
from tools.paths import PROJECT_ROOT, TOOLS_DIR

BuildTarget = Literal["template_debug", "template_release"]


def _resolve_scons_command() -> list[str]:
    """Find the scons binary, or fall back to python -m scons if it's not on PATH."""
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
    try:
        _ = input(msg)
    except (EOFError, KeyboardInterrupt, OSError, RuntimeError):
        # OSError: closed stdin (e.g. <&-). RuntimeError: lost sys.stdin.
        # Never traceback on pause.
        pass


def clear_screen() -> None:
    """Clear the screen. Does nothing if it fails, so the menu never crashes."""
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

    def _reader(stream, tag: str) -> None:
        try:
            assert stream is not None
            for line in iter(stream.readline, ""):
                q.put((tag, line))
        finally:
            q.put((tag, None))
            try:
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


def run_tool_script(script_filename: str) -> int:
    """Run one of the tool scripts in tools/. Returns exit code (0=ok)."""
    script_path = TOOLS_DIR / script_filename
    if not script_path.is_file():
        print(f"Error: tool script not found: {script_path}", file=sys.stderr)
        pause()
        return 1
    try:
        result = subprocess.run(
            [sys.executable, str(script_path)],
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


def run_scons_build(target: BuildTarget, *, timeout: int | None = None) -> int:
    """Build the GDExtension with SCons for the given target. Returns exit code."""
    godot_version = config.getGodotVersion()
    debug_symbols = config.getDebugSymbols()

    # Only apply LTO for template_release builds.
    # Debug builds MUST use lto=none for fast compilation and debugging.
    if target == "template_debug":
        lto_mode = "none"
    else:
        lto_mode = config.getLtoMode()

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
            print("\n" + "=" * 50)
            print(f"Compilation finished successfully ({mode_label} Build).")
            print(f"Target API: Godot {godot_version} | LTO: {lto_mode} | Debug Symbols: {debug_symbols}")
            print(f"A {mode_label.lower()} build was added to the bin/ folder.")
            print("The compile_commands.json file was also updated for IDE IntelliSense support.")
        else:
            print("\n" + "=" * 50, file=sys.stderr)
            print(f"Compilation FAILED ({mode_label} Build):", file=sys.stderr)
            print(  # noqa: E501
                stderr.strip() or "Unknown error occurred. Check output above for compiler messages.",
                file=sys.stderr,
            )
    except FileNotFoundError:
        print(  # noqa: E501
            "Error: 'scons' command not found. Make sure SCons is installed and available in your PATH.",
            file=sys.stderr,
        )
        print("Try: python -m pip install scons", file=sys.stderr)
        pause("\nPress Enter to continue...")
        return 127
    except (subprocess.SubprocessError, OSError) as e:
        print(f"An unexpected execution error occurred: {e}", file=sys.stderr)
        pause("\nPress Enter to continue...")
        return 1
    except subprocess.TimeoutExpired:
        print(f"Error: build timed out after {timeout}s (hung compiler?).", file=sys.stderr)
        pause("\nPress Enter to continue...")
        return 124

    pause("\nPress Enter to continue...")
    return returncode


def run_scons_clean() -> int:
    """Run scons -c to clean build files. Returns exit code."""

    scons_args = _resolve_scons_command() + [
        "-c",
    ]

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
            print(stderr.strip() or "Unknown error occurred.", file=sys.stderr)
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
