"""Switches the editor between debug/release binaries. Run: python tools/toggle_editor_target.py"""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))


from tools.config_manager import config
from tools.file_utils import safe_input
from tools.gdextension_file_helper import set_editor_target_mode
from tools.paths import get_gdextension_file_path
from tools.scons_helpers import clear_screen


def display_info_and_recommendations() -> None:
    """Explains debug vs release editor binaries."""
    print("-" * 75)
    print("ABOUT EDITOR BUILD TARGET (template_debug vs template_release):")
    print("-" * 75)
    print("• How It Works:")
    print("  By default, the Godot Editor loads binaries specified under '.debug' tags in")
    print("  your .gdextension manifest.")
    print()
    print("• Debug Target (template_debug):")
    print("  - Includes runtime safety checks, assertions, and faster compile times.")
    print("  - Best for daily feature development and C++ debugging.")
    print()
    print("• Release Target (template_release):")
    print("  - Uses maximum compiler speed optimizations (-O3 on GCC/Clang, /O2 on MSVC).")
    print("  - Combined with LTO, yields much faster execution inside the Godot Editor.")
    print("  - In-editor documentation and ClassDB bindings remain fully functional.")
    print()
    print("• Recommendations:")
    print("  1. 'debug':   Use while actively writing and debugging new C++ code.")
    print("  2. 'release': Switch before distributing your plugin or when working on")
    print("     performance-heavy editor tools (e.g., procedural generation, heavy math).")

    print(
        "\nYou can basically force the godot editor to use the release build (fully optimized) if you are dealing with editor tools."  # noqa: E501
    )
    print("-" * 75 + "\n")


def toggle_editor_target() -> None:
    """Rewrites the .debug entries to debug or release binaries."""
    clear_screen()
    print("GDExtension Editor Build Target Switcher by @realNikich\n")

    display_info_and_recommendations()

    current_mode = config.getEditorTargetMode()
    manifest_path = get_gdextension_file_path()

    print(f"Target Manifest: {manifest_path.name}")
    print(
        f"Current Editor Target: {'DEBUG (template_debug)' if current_mode == 'debug' else 'RELEASE (template_release)'}\n"  # noqa: E501
    )

    print("Options:")
    print("  [1] Set Editor to DEBUG mode (template_debug)")
    print("  [2] Set Editor to RELEASE mode (template_release)")
    print("  [q] Quit without changing")

    _raw = safe_input("\nSelect choice (1, 2, or q): ")
    if _raw is None:
        print("\nCancelled (no input).")
        sys.exit(0)
    choice = _raw.strip().lower()
    # Accept leading-zero variants ("01") like setup.py's numeric menus do.
    if choice not in ("q", "1", "2") and choice.lstrip("0") in ("1", "2"):
        choice = choice.lstrip("0")

    if choice == "q":
        print("Operation cancelled.")
        sys.exit(0)

    if choice == "1":
        new_mode = "debug"
    elif choice == "2":
        new_mode = "release"
    else:
        print("Invalid selection.")
        sys.exit(1)

    previous_mode = config.getEditorTargetMode()
    if previous_mode not in ("debug", "release"):
        previous_mode = "debug"
    # Byte-level backup: rollback must restore the exact manifest even if the
    # failed write left a half file or a successful manifest write was followed
    # by a failed config write (re-running set_* would re-sync + can fail again).
    try:
        _manifest_backup = manifest_path.read_bytes()
    except OSError:
        _manifest_backup = None
    try:
        set_editor_target_mode(new_mode)
        config.setEditorTargetMode(new_mode)
        mode_str = "DEBUG (template_debug)" if new_mode == "debug" else "RELEASE (template_release)"
        print(f"\nSuccessfully updated Editor Build Target to: {mode_str}")
        print(f"Updated tools/config.json and {manifest_path.name}.")
    except (OSError, RuntimeError, ValueError) as e:
        # Restore exact bytes first (authoritative), then config.
        if _manifest_backup is not None:
            try:
                _tmp = manifest_path.with_name(manifest_path.name + ".restore.tmp")
                _tmp.write_bytes(_manifest_backup)
                import os as _os

                _os.replace(str(_tmp), str(manifest_path))
            except OSError:
                pass
        try:
            config.setEditorTargetMode(previous_mode)
        except OSError:
            pass
        print(  # noqa: E501
            f"\nError updating .gdextension file: {e}. Check the file is not locked and you have write permission.",
            file=sys.stderr,
        )
        _ = safe_input("\nPress Enter to continue...")
        sys.exit(1)

    _ = safe_input("\nPress Enter to continue...")


if __name__ == "__main__":
    try:
        toggle_editor_target()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(0)
