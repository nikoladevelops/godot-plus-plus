"""Wipes bin/ + SCons artifacts. Run: python tools/clean_build.py"""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.file_utils import robust_rmtree, safe_input
from tools.paths import PROJECT_ROOT, get_plugin_dir
from tools.scons_helpers import clear_screen, pause, run_scons_clean


def _safe_rmtree(path: Path, label: str) -> None:
    try:
        if path.is_symlink():
            path.unlink()
            print(f"Removed symlinked {label}: {path}")
            return
        if path.exists() and path.is_dir():
            robust_rmtree(path)
            print(f"Removed {label}: {path}")
    except OSError as e:
        print(f"Warning: Could not remove {path}: {e}", file=sys.stderr)


def clean_bin_directories() -> None:
    """
    Cleans the root bin directory and the target project's plugin bin directory if they exist.
    Cross-OS: handles read-only files, symlinks, spaces, locks.
    """
    print("\nCleaning local bin directories...")

    # Clean root bin directory
    _safe_rmtree(PROJECT_ROOT / "bin", "root bin directory")

    # Clean targeted project's plugin bin directory
    try:
        plugin_bin = get_plugin_dir() / "bin"
    except (OSError, ValueError, RuntimeError) as e:
        print(f"Warning: could not resolve plugin bin: {e}", file=sys.stderr)
        return
    _safe_rmtree(plugin_bin, "project plugin bin directory")


if __name__ == "__main__":
    clear_screen()
    print("GDExtension SCons Clean Tool by @realNikich\n")
    print("This tool will run 'scons -c' and clean up all compiled bin directories.")
    print("-" * 50 + "\n")

    try:
        raw_choice = safe_input("Press Enter to proceed with cleaning, or type 'q' to quit: ")
        if raw_choice is None:
            print("\nCancelled.")
            sys.exit(0)
        choice = raw_choice.strip().lower()
    except KeyboardInterrupt:
        print("\nCancelled.")
        sys.exit(0)

    if choice == "q":
        print("Quitting...")
        sys.exit(0)

    rc = run_scons_clean()
    if rc != 0:
        print("Warning: 'scons -c' reported failure; continuing with bin cleanup anyway.", file=sys.stderr)
    clean_bin_directories()

    pause("\nPress Enter to finish...")
