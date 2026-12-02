"""Copies the built addon (addons/<plugin>/: libraries, .gdextension, icons)
into every extra project folder of config.json (extraProjectFolders), so a
second project (a game, a demo) always runs the latest build. A folder that is
missing or is not a Godot project is skipped with one line. Runs after every
successful build (tools/scons_helpers.py); run this file to sync by hand.

Run: python tools/sync_project_folders.py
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
from tools.file_utils import robust_copytree
from tools.paths import PROJECT_ROOT, get_plugin_dir


def resolve(folder: str) -> Path:
    """An extra folder as an absolute path (relative ones are based on the repository)."""
    p = Path(folder).expanduser()
    return p if p.is_absolute() else (PROJECT_ROOT / p).resolve()


def sync_extra_project_folders(quiet: bool = False) -> list[tuple[str, str]]:
    """Returns [(folder, status)]: synced, missing, not a Godot project, same as
    the main project, nothing built yet, or the copy error."""
    source = get_plugin_dir()
    results: list[tuple[str, str]] = []
    for folder in config.getExtraProjectFolders():
        target_project = resolve(folder)
        if not target_project.is_dir():
            status = "missing"
        elif not (target_project / "project.godot").is_file():
            status = "not a Godot project"
        elif target_project.resolve() == source.parent.parent.resolve():
            status = "same as the main project"
        elif not source.is_dir():
            status = "nothing built yet"
        else:
            try:
                robust_copytree(source, target_project / "addons" / source.name)
                status = "synced"
            except (OSError, ValueError) as e:
                status = f"copy failed: {e}"
        results.append((str(target_project), status))
        if not quiet:
            print(f"Extra project {target_project}: {status}")
    return results


if __name__ == "__main__":
    if not config.getExtraProjectFolders():
        print(
            "No extra project folders set (setup.py > Godot Engine & Version Settings > Manage Extra Project Folders)."
        )
    sync_extra_project_folders()
