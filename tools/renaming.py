"""Renames the plugin everywhere (root manifest, addons dir, entry symbol). Run: python tools/renaming.py"""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import os
import re
from collections.abc import Sequence
import shutil

from tools.config_manager import config
from tools.file_utils import robust_rmtree, safe_input
from tools.gdextension_file_helper import (
    purge_old_project_gdextension,
    sync_gdextension_to_target_project,
)
from tools.paths import (
    PROJECT_ROOT,
    SRC_DIR,
    sanitize_plugin_name,
    get_gdextension_file_path,
    get_gdextension_file_path_for,
    get_godot_project_dir,
    get_plugin_dir,
    get_plugin_dir_for,
)

# Global state for rollback tracking
renamed_paths = []  # tuples of (new_path, old_path)
file_backups = {}  # path -> original content


def sanitize_and_validate_filename(name: str) -> str | None:
    """Cleans a plugin name. 'My Plugin!' -> 'my_plugin', digits-first -> None."""
    cleaned = re.sub(r"\s+", "_", name.strip())
    cleaned = re.sub(r"[^a-zA-Z0-9_]", "", cleaned)
    if not cleaned or cleaned[0].isdigit():
        return None
    reserved_names = {
        "CON",
        "PRN",
        "AUX",
        "NUL",
        *(f"COM{i}" for i in range(1, 10)),
        *(f"LPT{i}" for i in range(1, 10)),
    }
    if cleaned.upper() in reserved_names:
        return None
    if cleaned.endswith(".") or cleaned.endswith(" "):
        return None
    return cleaned.lower()


def verify_paths_exist(paths: list[str]) -> None:
    """Exits 1 with a readable list when a required file is missing."""
    missing: list[str] = []
    for p in paths:
        try:
            # Use Path for cross-platform handling of Windows drives and UNC on any host
            # Also handle paths with mixed slashes and drive letters
            if not Path(p).exists():
                # Fallback to os.path.exists for \\?\ long paths on Windows
                if not os.path.exists(p):
                    missing.append(p)
        except (OSError, ValueError, RuntimeError):
            missing.append(p)

    if missing:
        print("Error: Required path(s) do not exist. This often happens on Windows when", file=sys.stderr)
        print("the project is on a different drive or the path was pasted with quotes.", file=sys.stderr)
        for path in missing:
            try:
                exists_via_path = Path(path).exists()
                exists_via_os = os.path.exists(path)
            except (OSError, ValueError, RuntimeError):  # noqa: BLE001 - existence check must never crash
                exists_via_path = False
                exists_via_os = False
            print(  # noqa: E501
                f"  - Missing: {path!r} (Path.exists={exists_via_path}, os.path.exists={exists_via_os})",
                file=sys.stderr,
            )
            # Hint for Windows backslashes vs POSIX
            if "\\" in path and os.name != "nt":
                print(  # noqa: E501
                    "    Hint: Path contains backslashes but you are on POSIX. On Windows this is normal.",
                    file=sys.stderr,
                )
        print(f"Current PROJECT_ROOT: {PROJECT_ROOT}", file=sys.stderr)
        print(  # noqa: E501
            f"Current get_godot_project_dir(): {get_godot_project_dir()} (exists={get_godot_project_dir().exists()})",
            file=sys.stderr,
        )
        sys.exit(1)


def backup_file(path: str) -> None:
    """Stores the file text so a failed rename can put it back."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            file_backups[path] = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not backup {path}: {e}") from e


def restore_file_contents() -> None:
    """Writes every backup back to disk (rollback path)."""
    from tools.file_utils import atomic_write_text

    for path, content in file_backups.items():
        try:
            atomic_write_text(Path(path), content)
        except OSError as e:
            print(f"Warning: Could not restore file {path}: {e}. Check file permissions.", file=sys.stderr)


def rename_path(old_path: str, new_path: str, track: bool = True) -> None:
    """Moves a file/dir, even across drives (C: -> E:) via copy fallback."""
    # Use shutil.move for cross-device and cross-drive support on Windows (C: -> E:)
    # and fallback to os.rename for same-device atomic rename.
    try:
        os.rename(old_path, new_path)
    except OSError as e:
        # EXDEV cross-device/drive link error -> fallback to copy+delete via shutil.move
        # Windows cross-drive also raises EXDEV or generic OSError with winerror 17/183
        if getattr(e, "errno", None) == 18 or "EXDEV" in str(e) or "Invalid cross-device" in str(e):
            shutil.move(old_path, new_path)
        elif os.name == "nt" and getattr(e, "winerror", None) in (17, 183, 115, 206):
            # Windows specific: 17=ERROR_NOT_SAME_DEVICE, 115, 206=path too long.
            # NOTE: 183=already exists is NOT auto-merged: fail instead of nesting.
            if getattr(e, "winerror", None) == 183 and Path(new_path).exists():
                raise OSError(f"Destination already exists, refusing to merge: {new_path}") from e
            shutil.move(old_path, new_path)
        else:
            raise
    if track:
        renamed_paths.append((new_path, old_path))


def rollback_renames() -> None:
    """Undoes every tracked rename in reverse order."""
    for new_path, old_path in reversed(renamed_paths):
        try:
            # Use same cross-device logic as forward rename (not bare os.rename).
            rename_path(new_path, old_path, track=False)
        except OSError as e:
            print(  # noqa: E501
                f"Warning: Could not rollback rename {new_path} -> {old_path}: {e}. Check file permissions.",
                file=sys.stderr,
            )


def delete_bin_folders(paths: list[str]) -> None:
    """Deletes build output dirs. Skips symlinks-to-nowhere and filesystem root."""
    for path in paths:
        if not path:
            continue
        try:
            # Never follow symlinks; never delete filesystem root.
            p = Path(path)
            try:
                resolved = p.resolve(strict=False)
            except (OSError, RuntimeError):
                resolved = p
            if len(resolved.parts) <= 1:
                print(f"Warning: refusing to delete suspicious path: {path}", file=sys.stderr)
                continue
            if p.is_symlink():
                try:
                    p.unlink()
                except OSError as e:
                    print(f"Warning: Could not delete symlink {path}: {e}.", file=sys.stderr)
            elif p.is_dir():
                try:
                    robust_rmtree(p)
                except OSError as e:
                    print(f"Warning: Could not delete folder {path}: {e}. Check file permissions.", file=sys.stderr)
        except OSError as e:
            print(f"Warning: Could not delete folder {path}: {e}. Check file permissions.", file=sys.stderr)


def edit_file_with_subs(path: str, subs: Sequence[tuple[str, str, int]]) -> None:
    """Backs up then applies regex replacements to one file."""
    from tools.file_utils import atomic_write_text

    backup_file(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not read {path}: {e}") from e
    for pattern, repl, flags in subs:
        content = re.sub(pattern, repl, content, flags=flags)
    atomic_write_text(Path(path), content)


def edit_register_types(path: str, new_name: str) -> None:
    """Points the GDExtension entry symbol and the load check class at the new plugin name."""
    subs = [
        (r"(GDExtensionBool GDE_EXPORT )\w+(_init\s*\()", r"\1" + new_name.lower() + r"\2", re.IGNORECASE),
        (r"\bPluginLoadCheck_\w+", "PluginLoadCheck_" + new_name.lower(), 0),
    ]
    edit_file_with_subs(path, subs)


def edit_gdextension_contents(path: str, old_name: str, new_name: str) -> None:
    """Updates entry symbols and library path references."""
    from tools.file_utils import atomic_write_text

    backup_file(path)
    try:
        with open(path, "r", encoding="utf-8") as f:
            content = f.read()
    except (OSError, UnicodeDecodeError) as e:
        raise OSError(f"Could not read {path}: {e}") from e

    # Update entry symbol
    content = re.sub(
        r'entry_symbol\s*=\s*"[^"]*_init"', f'entry_symbol = "{new_name.lower()}_init"', content, flags=re.IGNORECASE
    )

    # Update library file/path references containing the old plugin name
    lines = content.splitlines(keepends=True)
    updated_lines = []
    in_target_section = False

    lib_pattern = re.compile(rf"lib{re.escape(old_name)}\.", flags=re.IGNORECASE)
    path_pattern = re.compile(rf"/{re.escape(old_name)}\.", flags=re.IGNORECASE)
    dll_pattern = re.compile(rf"\b{re.escape(old_name)}\.", flags=re.IGNORECASE)

    for line in lines:
        stripped = line.strip()
        # Tolerant header match (case, inner whitespace, trailing ;-comments),
        # same as gdextension_file_helper.split_section_header.
        from tools.gdextension_file_helper import split_section_header

        header = split_section_header(stripped)
        if header is not None:
            in_target_section = header in ("[libraries]", "[dependencies]", "[icons]")

        if in_target_section and not stripped.startswith(";"):
            line = lib_pattern.sub(f"lib{new_name.lower()}.", line)
            line = path_pattern.sub(f"/{new_name.lower()}.", line)
            line = dll_pattern.sub(f"{new_name.lower()}.", line)

        updated_lines.append(line)

    atomic_write_text(Path(path), "".join(updated_lines))


def update_plugin_name(new_name: str) -> None:
    """Full rename: manifest, addons dir, C++ entry, config, re-sync. Rolls back on failure."""
    old_raw = config.getPluginName()
    # Sanitized resolution (single source of truth in paths.py): a hand-edited
    # config ("My Plugin!") lives on disk under the fallback, so raw string
    # building would look for files that never existed.
    old_sanitized = sanitize_plugin_name(old_raw)
    new_name_lower = new_name.lower()

    if old_sanitized == new_name_lower:
        print("Error: The new plugin name is identical to the current one.", file=sys.stderr)
        sys.exit(1)

    old_name = old_sanitized  # manifest/folder patterns below expect sanitized form
    old_plugin_dir = get_plugin_dir()
    new_plugin_dir = get_plugin_dir_for(new_name_lower)

    root_old_gdextension = get_gdextension_file_path()
    root_new_gdextension = get_gdextension_file_path_for(new_name_lower)
    register_types_path = SRC_DIR / "register_types.cpp"

    # Required gates: root manifest + C++ entry. A missing project addon dir
    # (fresh checkout / never synced / different drive) is a warning, not a
    # hard abort — the forward rename skips it and re-syncs afterwards.
    try:
        _addon_missing = not old_plugin_dir.exists()
    except OSError:
        _addon_missing = False
    if _addon_missing:
        print(
            f"Note: project addon dir not found ({old_plugin_dir}), continuing with root rename + re-sync.",
            file=sys.stderr,
        )
    verify_paths_exist([str(root_old_gdextension), str(register_types_path)])

    try:
        # Purge stale/locked manifest files from the target test project first
        purge_old_project_gdextension(old_name)

        # Rename plugin folder inside project addons (if it exists)
        if old_plugin_dir.exists():
            rename_path(str(old_plugin_dir), str(new_plugin_dir))

        # Rename root workspace .gdextension manifest
        rename_path(str(root_old_gdextension), str(root_new_gdextension))

        # Clean compiled binaries directories
        bin_paths: list[str] = [str(PROJECT_ROOT / "bin")]
        try:
            if new_plugin_dir.exists():
                bin_paths.append(str(new_plugin_dir / "bin"))
        except OSError:
            pass
        delete_bin_folders(bin_paths)

        # Update C++ source entry points, root gdextension contents, and configuration state
        # (config last: rollback below restores the old name if sync fails).
        edit_register_types(str(register_types_path), new_name_lower)
        edit_gdextension_contents(str(root_new_gdextension), old_name, new_name_lower)
        config.setPluginName(new_name_lower)

        # Re-sync the newly updated root manifest to the test project cleanly
        try:
            sync_gdextension_to_target_project()
        except (OSError, RuntimeError, ValueError) as e:
            print(f"Warning: post-rename sync failed ({e}); restoring previous name.", file=sys.stderr)
            try:
                config.setPluginName(old_name)
            except (OSError, ValueError):
                pass
            raise

        print("\nPlugin renamed successfully via config.json!")
        print("Root .gdextension contents updated, stale test project manifests purged, and clean template resynced.")
        print("Please recompile the plugin to generate fresh binaries.\n")
        _ = safe_input("Press Enter to continue...")
        # Clear global state on success so subsequent runs in same process don't carry stale backups
        renamed_paths.clear()
        file_backups.clear()

    except OSError as e:
        print(f"Error: File operation failed: {e}. Check permissions and that the project is closed.", file=sys.stderr)
        print("Rolling back changes...", file=sys.stderr)
        restore_file_contents()
        rollback_renames()
        renamed_paths.clear()
        file_backups.clear()
        print("Rollback complete.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:  # noqa: BLE001 - rename involves multiple steps, any failure should trigger rollback
        print(f"Error: Unexpected failure: {e}", file=sys.stderr)
        print("Rolling back changes...", file=sys.stderr)
        restore_file_contents()
        rollback_renames()
        renamed_paths.clear()
        file_backups.clear()
        print("Rollback complete.", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    print("GDExtension Plugin Renaming Tool by @realNikich\n")
    print("Warning: Plugin names are normalized to lowercase for proper Godot convention.")
    print("Warning: Ensure your target test project is closed before running this script.")
    print("\n")

    # `python setup.py rename <name>` (scripts, agents) or the prompt (menu).
    _raw_name = sys.argv[1] if len(sys.argv) > 1 else safe_input("Please enter your new plugin name or 'q' to quit: ")
    if _raw_name is not None and _raw_name.strip().startswith("-"):
        print(f"'{_raw_name.strip()}' is an option, not a plugin name: python setup.py rename <new_name>")
        sys.exit(2)
    if _raw_name is None:
        print("\nCancelled (no input).")
        sys.exit(0)
    new_plugin_name = _raw_name.strip()

    if new_plugin_name.lower() == "q":
        print("Quitting...")
        sys.exit(0)

    sanitized = sanitize_and_validate_filename(new_plugin_name)

    if not sanitized:
        print("Error: Invalid plugin name format.", file=sys.stderr)
        sys.exit(1)
    else:
        update_plugin_name(sanitized)
