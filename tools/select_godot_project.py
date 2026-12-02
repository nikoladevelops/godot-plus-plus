"""Picks the target Godot project folder. Run: python tools/select_godot_project.py"""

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
from tools.paths import PROJECT_ROOT, normalize_user_path
from tools.scons_helpers import clear_screen


def display_info() -> None:
    """Explains how the project folder is used."""
    print("-" * 75)
    print("ABOUT TARGET GODOT PROJECT SWITCHER:")
    print("-" * 75)
    print("• Switch Target Projects Easily:")
    print("  Choose which Godot project folder receives the compiled binaries.")
    print("  You can target projects inside your workspace or completely anywhere")
    print("  else on your filesystem using full/custom paths (no copy-pasting needed).")
    print()
    print("• Auto-Discovery & Custom Paths:")
    print("  - Automatically scans your workspace root for local projects.")
    print("  - Allows pasting or inputting an absolute/custom path to any external project.")
    print("-" * 75 + "\n")


def is_valid_godot_project(path: Path) -> bool:
    """Verifies if a given path points to a valid Godot project folder."""
    try:
        if not path.is_dir():
            return False
    except OSError:
        return False
    try:
        # project.godot is authoritative; .godot/-only dirs are NOT valid projects.
        if (path / "project.godot").is_file():
            return True
    except OSError:
        return False
    return False


def discover_godot_projects() -> list[Path]:
    """
    Scans immediate subdirectories of PROJECT_ROOT for Godot projects.
    Per-dir errors isolated; deterministic sorted output.
    """
    godot_projects = []
    try:
        items = sorted(PROJECT_ROOT.iterdir(), key=lambda p: p.name.lower())
    except (PermissionError, OSError):
        return []

    for item in items:
        try:
            if is_valid_godot_project(item):
                godot_projects.append(item)
        except OSError:
            continue

    return sorted(godot_projects, key=lambda p: p.name.lower())


def stored_project_folder(folder: Path) -> str:
    """What config.json keeps: '' for test_project (the default), a path relative to the
    repository for a project inside it (tools/config.json is committed: never anyone's
    absolute path for a folder every clone has), the absolute path otherwise."""
    try:
        resolved = folder.resolve(strict=False)
        root = PROJECT_ROOT.resolve(strict=False)
    except (OSError, RuntimeError):
        return str(folder)
    if resolved == root / "test_project":
        return ""
    if root in resolved.parents:
        return resolved.relative_to(root).as_posix()
    return str(resolved)


def select_godot_project() -> None:
    """Lists workspace projects + custom path option, saves your pick."""
    clear_screen()
    print("Select Godot Project Folder Tool by @realNikich\n")

    display_info()

    current_project = config.getGodotProjectFolder()
    print(f"Currently Active Target Project Path/Folder: '{current_project}'\n")

    discovered_projects = discover_godot_projects()

    print("Discovered Godot Projects in Workspace:")
    if not discovered_projects:
        print("  (No projects automatically found in workspace root)")
    else:
        from tools.paths import get_godot_project_dir as _active_dir

        try:
            _active_resolved = str(_active_dir().resolve(strict=False)).lower()
        except (OSError, RuntimeError):
            _active_resolved = ""
        for idx, proj_path in enumerate(discovered_projects, start=1):
            try:
                _is_current = str(proj_path.resolve(strict=False)).lower() == _active_resolved
            except (OSError, RuntimeError):
                _is_current = str(proj_path) == current_project or proj_path.name == current_project
            is_current = " (Active)" if _is_current else ""
            print(f"  [{idx}] {proj_path} {is_current}")

    print("\nOptions:")
    print("  [p] Provide a custom folder path (absolute or external to workspace)")
    print("  [q] Quit without changing\n")

    while True:
        _c = safe_input("Select workspace project number, 'p' for custom path, or 'q': ")
        if _c is None:
            print("\nCancelled (no input).")
            sys.exit(0)
        choice = _c.strip().lower()

        if choice == "q":
            print("Operation cancelled.")
            sys.exit(0)

        if choice == "p":
            print("\nEnter the absolute or relative path to the external Godot project folder:")
            _u = safe_input("> ")
            if _u is None or not _u.strip():
                print("\nCancelled.")
                continue
            user_input = _u.strip()
            custom_path = normalize_user_path(user_input)

            if not custom_path or not is_valid_godot_project(custom_path):
                print("\nError: The provided path is either invalid or does not contain a 'project.godot' file!")
                _ = safe_input("Press Enter to try again...")
                clear_screen()
                display_info()
                continue

            # Save full absolute path string for ultimate flexibility across systems.
            # Don't resolve() foreign-OS absolutes (E:\ on Linux) or \\?\ prefixes:
            # resolving would mangle them into CWD-relative garbage.
            from tools.paths import is_absolute_cross_platform

            try:
                from pathlib import PureWindowsPath as _PWP

                _foreign = is_absolute_cross_platform(str(custom_path)) and _PWP(str(custom_path)).is_absolute()
            except (OSError, ValueError):
                _foreign = False
            try:
                final_path_str = str(custom_path) if _foreign else str(custom_path.resolve(strict=False))
            except (OSError, RuntimeError):
                final_path_str = str(custom_path)
            if not _foreign:
                final_path_str = stored_project_folder(Path(final_path_str))
            config.setGodotProjectFolder(final_path_str)

            print(f"\nSuccessfully set active Godot project path to: '{final_path_str or 'test_project'}'")
            print("SCons will now copy compiled binaries directly into this external project folder.")
            _ = safe_input("\nPress Enter to continue...")
            return

        if choice.isdigit():
            idx = int(choice)
            if 1 <= idx <= len(discovered_projects):
                selected_dir = discovered_projects[idx - 1]
                final_path_str = stored_project_folder(selected_dir)
                config.setGodotProjectFolder(final_path_str)

                print(f"\nSuccessfully set active Godot project folder to: '{final_path_str or 'test_project'}'")
                print("SCons will now copy compiled binaries directly into this project folder.")
                _ = safe_input("\nPress Enter to continue...")
                return
            print(f"Invalid number! Enter 1-{len(discovered_projects)}, 'p', or 'q'.")
            continue

        print("Invalid selection! Enter a valid number, 'p', or 'q'.")


if __name__ == "__main__":
    try:
        select_godot_project()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(0)
