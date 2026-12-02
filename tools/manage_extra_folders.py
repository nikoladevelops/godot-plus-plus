"""Lists, adds and removes the extra Godot project folders that receive the
addon after every successful build (see tools/sync_project_folders.py).

Run: python tools/manage_extra_folders.py
"""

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
from tools.scons_helpers import clear_screen, pause
from tools.sync_project_folders import resolve, sync_extra_project_folders


def main() -> None:
    while True:
        clear_screen()
        folders = config.getExtraProjectFolders()
        print("Extra project folders (each gets addons/ copied after every successful build):")
        for i, folder in enumerate(folders, start=1):
            p = resolve(folder)
            state = (
                "ok" if (p / "project.godot").is_file() else ("missing" if not p.exists() else "not a Godot project")
            )
            print(f"  {i}. {folder}  [{state}]")
        if not folders:
            print("  (none)")
        print("\n  a. Add a folder   r. Remove a folder   s. Sync now   q. Back")
        choice = (safe_input("Select an option: ") or "q").strip().lower()
        if choice == "q":
            return
        if choice == "a":
            path = (
                safe_input("Path of the Godot project folder (absolute, or relative to the repository): ") or ""
            ).strip()
            if path:
                config.setExtraProjectFolders(folders + [path])
        elif choice == "r" and folders:
            n = (safe_input("Number to remove: ") or "").strip()
            if n.isdigit() and 1 <= int(n) <= len(folders):
                config.setExtraProjectFolders([f for i, f in enumerate(folders, start=1) if i != int(n)])
        elif choice == "s":
            sync_extra_project_folders()
            pause()


if __name__ == "__main__":
    main()
