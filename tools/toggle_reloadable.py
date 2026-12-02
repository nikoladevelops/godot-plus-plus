"""Switches hot reloading (reloadable true/false). Run: python tools/toggle_reloadable.py"""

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
from tools.gdextension_file_helper import set_reloadable
from tools.paths import get_gdextension_file_path
from tools.scons_helpers import clear_screen


def display_info_and_recommendations() -> None:
    """Explains hot reload pros and cons."""
    print("-" * 75)
    print("ABOUT GDEXTENSION HOT RELOADING (reloadable = true / false):")
    print("-" * 75)
    print("• What is Hot Reloading?")
    print("  When reloadable = true, Godot unloads and reloads your binary DLL/.so")
    print("  on-the-fly whenever SCons finishes compiling a new build, WITHOUT needing")
    print("  to restart the Godot Editor.")
    print()
    print("• Advantages of 'reloadable = true' (Development Mode):")
    print("  - Extremely fast iteration cycles: edit C++ code -> build -> see results immediately.")
    print("  - Keeps your scene tree open and preserves editor state while hacking.")
    print()
    print("• Disadvantages & Risks of Hot Reloading:")
    print("  - Crash Potential: If hot reloading occurs while an object defined by your C++")
    print("    extension is active in the editor, Godot MAY CRASH.")
    print("  - Static / Singleton State: Static variables inside C++ are reset on reload.")
    print("  - ClassDB Changes: Adding/removing member variables or binding new methods")
    print("    during hot reload sometimes requires an editor restart anyway.")
    print("  - Measured: a hot reload at a fresh project's FIRST editor launch corrupted the")
    print("    heap (BlastBullets2D: 5 of 20 launches aborted, 0 of 20 with it off).")
    print("  - Docs: after a hot reload that changed only documentation, the running editor")
    print("    keeps the old class reference until Project > Reload Current Project.")
    print()
    print("• Default: OFF. Exported plugins always ship with reloadable = false (export tool).")
    print("  Without hot reload: rebuild, then Project > Reload Current Project (a few seconds).")
    print()
    print("• Recommendations:")
    print("  1. Turned ON (true):  Use during active daily C++ logic development.")
    print("  2. Turned OFF (false): Turn off before final testing, production release,")
    print("     or if you experience random editor crashes during re-compilation.")
    print("-" * 75 + "\n")


def toggle_reloadable() -> None:
    """Writes reloadable = true/false to the manifest."""
    clear_screen()
    print("GDExtension Reloadable Switcher Tool by @realNikich\n")

    display_info_and_recommendations()

    current_status = config.getReloadable()
    manifest_path = get_gdextension_file_path()

    print(f"Target Manifest: {manifest_path.name}")
    print(
        f"Current Hot Reload Status: {'ENABLED (reloadable = true)' if current_status else 'DISABLED (reloadable = false)'}\n"  # noqa: E501
    )

    print("Options:")
    print("  [1] Enable Hot Reloading (reloadable = true)")
    print("  [2] Disable Hot Reloading (reloadable = false)")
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
        new_status = True
    elif choice == "2":
        new_status = False
    else:
        print("Invalid selection.")
        sys.exit(1)

    # Save to config.json (JSON native boolean) and .gdextension manifest (reloadable = true/false)
    previous_status = config.getReloadable()
    # Byte-level backup: restore exact manifest on failure (see toggle_editor_target).
    try:
        _manifest_backup = manifest_path.read_bytes()
    except OSError:
        _manifest_backup = None
    try:
        set_reloadable(new_status)
        config.setReloadable(new_status)
        status_str = "ENABLED (reloadable = true)" if new_status else "DISABLED (reloadable = false)"
        print(f"\nSuccessfully set Hot Reloading to: {status_str}")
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
            config.setReloadable(previous_status)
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
        toggle_reloadable()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(0)
