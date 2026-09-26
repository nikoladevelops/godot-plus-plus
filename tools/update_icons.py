"""Copies icons/ into the project + updates [icons]. Run: python tools/update_icons.py. Returns 0 ok, 1 error."""
from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import shutil

from tools.config_manager import config
from tools.file_utils import robust_rmtree, safe_input
from tools.gdextension_file_helper import update_icons_in_gdextension
from tools.paths import (
    ICONS_SOURCE_DIR,
    _sanitize_plugin_name,
    get_gdextension_file_path,
    get_godot_project_dir,
    get_plugin_dir,
)
from tools.scons_helpers import clear_screen


def print_instructions_and_prompt(project_folder: str, plugin_name: str) -> bool:
    """Displays Godot icon creation guidelines and asks for confirmation."""
    clear_screen()
    print("Update GDExtension Node Icons Tool\n")

    print(f"Target Project Folder : {project_folder}")
    print(f"Target Plugin File    : {plugin_name}/{plugin_name}.gdextension\n")

    print("HOW IT WORKS:")
    print("  1. Place your SVG icon files in the root 'icons/' folder.")
    print("  2. Name each icon EXACTLY like its C++ Node class (e.g., 'ItemData.svg').")
    print("  3. Cleans destination icon directory and wipes stale Godot .import files.")
    print("  4. Copies new SVGs and updates the [icons] block in .gdextension.\n")

    print("GODOT ICON GUIDELINES & COLOR PALETTE:")
    print("  • Recommended Size : 16 x 16 pixels (SVG format)")
    print("  • 2D Nodes (#8da5f3): Soft Light Blue")
    print("  • 3D Nodes (#fc7f7f): Soft Red / Salmon")
    print("  • GUI Nodes (#8eef97): Soft Green")
    print("  • General Nodes (#e0e0e0) / Dark Theme Accent (#41b0f6)\n")

    print("-" * 50)

    while True:
        _raw = safe_input("Are you sure you want to update node icons now? (y/q): ")
        if _raw is None:
            print("\nOperation cancelled (no input).")
            return False
        user_input = _raw.strip().lower()
        if user_input == "y":
            return True
        elif user_input == "q":
            print("\nOperation cancelled.")
            return False
        else:
            print("Invalid input. Please enter 'y' to proceed or 'q' to quit.")


def clean_destination_directory(project_icons_dest: Path, godot_imported_dir: Path) -> None:
    """
    Completely wipes the destination icons directory (including old .import files)
    and removes matching imported cache files in .godot/imported/.
    Cross-OS: robust rmtree (read-only/locks), case-insensitive cache match.
    """
    if project_icons_dest.exists():
        print("Cleaning old icons and stale .import files...")
        try:
            robust_rmtree(project_icons_dest)
        except OSError as e:
            print(f"Warning: could not fully clean {project_icons_dest}: {e}", file=sys.stderr)

    # Re-create fresh destination directory
    try:
        project_icons_dest.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        raise OSError(f"Could not create icons dir {project_icons_dest}: {e}") from e

    # Clean .godot/imported cache for icon files to prevent stale import loops
    try:
        if godot_imported_dir.exists():
            for imported_file in godot_imported_dir.glob("*.md5"):
                lname = imported_file.name.lower()
                if "icons" in lname or "svg" in lname:
                    try:
                        imported_file.unlink(missing_ok=True)
                        imported_file.with_suffix(".stex").unlink(missing_ok=True)
                        imported_file.with_suffix(".ctex").unlink(missing_ok=True)
                        # Also drop .import sidecars (case-insensitive).
                        imported_file.with_suffix(".import").unlink(missing_ok=True)
                    except OSError:
                        pass
            # Uppercase variants on Linux (case-sensitive FS): *.MD5
            for imported_file in godot_imported_dir.glob("*.MD5"):
                lname = imported_file.name.lower()
                if "icons" in lname or "svg" in lname:
                    try:
                        imported_file.unlink(missing_ok=True)
                    except OSError:
                        pass
    except OSError as e:
        print(f"Warning: could not clean import cache: {e}", file=sys.stderr)


def update_gdextension_icons() -> int:
    """Copy icons + update [icons] manifest. Returns exit code (0=ok, 1=error).

    Return-code contract (used by setup.py wizard via run_tool_script and by
    __main__ via sys.exit): 0 success / nothing-to-do, 1 failure. Never raises
    on expected failures; unexpected OSError/ValueError propagate to __main__.
    """
    plugin_name = _sanitize_plugin_name(config.getPluginName())
    project_folder = config.getGodotProjectFolder()

    if not print_instructions_and_prompt(project_folder, plugin_name):
        return 0

    # Derive paths using central helpers from paths.py
    project_path = get_godot_project_dir()
    plugin_dir = get_plugin_dir()
    gdextension_file = get_gdextension_file_path()
    project_icons_dest = plugin_dir / "icons"
    godot_imported_dir = project_path / ".godot" / "imported"

    if not ICONS_SOURCE_DIR.exists():
        ICONS_SOURCE_DIR.mkdir(parents=True, exist_ok=True)
        print(f"\nCreated source directory: {ICONS_SOURCE_DIR}")
        print("Place your 16x16 .svg node icons there and run this script again.")
        _ = safe_input("\nPress Enter to continue...")
        return 0

    # Case-insensitive SVG discovery (Linux is case-sensitive, Windows is not).
    svg_files = list(ICONS_SOURCE_DIR.glob("*.svg")) + list(ICONS_SOURCE_DIR.glob("*.SVG"))
    # De-dup case variants pointing at same file (Windows).
    seen: set[str] = set()
    uniq: list[Path] = []
    for p in svg_files:
        try:
            key = str(p.resolve()).lower()
        except OSError:
            key = p.name.lower()
        if key not in seen:
            seen.add(key)
            uniq.append(p)
    svg_files = uniq
    if not svg_files:
        print(f"\nNo .svg icons found in: {ICONS_SOURCE_DIR}", file=sys.stderr)
        print("Please place your node SVG files inside the folder and try again.", file=sys.stderr)
        _ = safe_input("\nPress Enter to continue...")
        return 1

    if not gdextension_file.exists():
        print("\nError: Could not locate GDExtension file at:", file=sys.stderr)
        print(f"  {gdextension_file}", file=sys.stderr)
        print("Check your 'pluginName' and 'godotProjectFolder' settings in config.json.", file=sys.stderr)
        _ = safe_input("\nPress Enter to continue...")
        return 1

    # Wipe destination icons folder & import cache
    clean_destination_directory(project_icons_dest, godot_imported_dir)

    # Copy fresh SVGs and build mapping dictionary
    icon_mappings = {}
    print("\nCopying Fresh Icons:")
    for svg_file in svg_files:
        node_name = svg_file.stem  # e.g., 'ItemData'

        dest_file = project_icons_dest / svg_file.name
        try:
            shutil.copy2(svg_file, dest_file)
        except OSError as e:
            print(f"Warning: could not copy {svg_file.name}: {e}", file=sys.stderr)
            continue

        res_path = f"./icons/{svg_file.name}"
        icon_mappings[node_name] = res_path
        print(f"Copied & Mapped: {node_name} -> {res_path}")

    if svg_files and not icon_mappings:
        # Everything failed: writing an empty [icons] section would desync
        # the manifest from the (wiped) destination. Fail loudly instead.
        print("\nError: no icons could be copied; manifest left unchanged.", file=sys.stderr)
        _ = safe_input("\nPress Enter to continue...")
        return 1

    # Pass default path (handles resolving get_gdextension_file_path() automatically)
    update_icons_in_gdextension(icon_mappings)
    print(f"\nSuccessfully updated {len(icon_mappings)} icon(s) in '{gdextension_file.name}'!")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(update_gdextension_icons())
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(0)
    except (OSError, RuntimeError, ValueError) as e:
        print(f"\nError: {e}", file=sys.stderr)
        sys.exit(1)

    _ = safe_input("\nPress Enter to continue...")
