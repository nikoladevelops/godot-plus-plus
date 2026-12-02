"""Picks the Godot editor binary (validate, save, auto-detect). Run: python tools/select_godot_path.py"""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import os
import platform
import re
import shutil
import subprocess

from tools.config_manager import config
from tools.file_utils import safe_input
from tools.paths import normalize_user_path
from tools.scons_helpers import clear_screen

GODOT_PATTERN = re.compile(r"Godot|godot", re.IGNORECASE)


def display_info() -> None:
    """Explains what the path switcher does."""
    print("-" * 75)
    print("ABOUT GODOT ENGINE PATH SWITCHER:")
    print("-" * 75)
    print("• Executable Path Usage:")
    print("  Set the local path to your Godot Engine executable.")
    print("  This path is used by helper tools to run editor commands,")
    print("  generate GDExtension XML documentation, and execute tests.")
    print()
    print("• Target Version Matching:")
    print(f"  Current Target Godot Version: {config.getGodotVersion()}")
    print("  Ensure your selected Godot executable matches this version")
    print("  to prevent API mismatch errors.")
    print("-" * 75 + "\n")


def normalize_path(user_input: object) -> Path | None:
    """Backward-compat wrapper. Delegates to paths.normalize_user_path (single source of truth)."""
    # Core sanitization lives in paths.normalize_user_path (None-safe, non-str-safe).
    result = normalize_user_path(user_input)  # type: ignore[arg-type]
    if result is None and isinstance(user_input, str) and user_input.strip().strip('"').strip("'"):
        print(f"Error resolving path '{user_input.strip().strip(chr(34)).strip(chr(39))}'")
    return result


def handle_macos_app_bundle(path: Path) -> Path:
    """
    Resolves macOS .app bundle folders down to the inner binary executable.
    Handles 'Godot.app', trailing slashes, and direct paths to the MacOS binary.
    Cross-OS: works on any host so a shared-drive .app still resolves (validation
    will fail gracefully off-mac, but path handling never crashes on spaces/drives).
    """
    try:
        name = path.name
        is_app = path.suffix.lower() == ".app" or name.lower().endswith(".app")
        if is_app and path.is_dir():
            macos_dir = path / "Contents" / "MacOS"
            try:
                if macos_dir.is_dir():
                    # Deterministic: sorted, prefer Godot-named binaries.
                    candidates = sorted(macos_dir.iterdir(), key=lambda p: p.name.lower())
                    for bin_file in candidates:
                        try:
                            if bin_file.is_file() and GODOT_PATTERN.search(bin_file.name):
                                return bin_file
                        except OSError:
                            continue
                    # Fallback: first executable file inside MacOS dir.
                    for bin_file in candidates:
                        try:
                            if bin_file.is_file():
                                return bin_file
                        except OSError:
                            continue
            except OSError:
                pass
    except OSError:
        pass
    return path


def find_godot_in_dir(directory: Path) -> Path | None:
    """Searches a given directory for a binary executable matching 'Godot' or 'godot'."""
    try:
        if not directory.is_dir():
            return None
    except OSError:
        return None

    ext = ".exe" if platform.system() == "Windows" else ""

    try:
        # Deterministic order across OS (iterdir order is OS-dependent).
        entries = sorted(directory.iterdir(), key=lambda p: p.name.lower())
    except (PermissionError, OSError):
        return None

    for entry in entries:
        try:
            if entry.is_file() and GODOT_PATTERN.search(entry.name) and (not ext or entry.name.lower().endswith(ext)):
                return entry
        except OSError:
            continue

    return None


def validate_godot_binary(exe_path: Path) -> str | None:
    """Runs `<exe_path> --version` cross-platform to verify binary and extract version string."""
    try:
        if not exe_path.is_file():
            return None
    except OSError:
        return None

    try:
        # Use shell=False always. List form handles spaces cross-platform; shell=True with list is incorrect on Windows.
        result = subprocess.run(
            [str(exe_path), "--version"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=15,
            check=False,
        )
        output = (result.stdout or "").strip() or (result.stderr or "").strip()
        if result.returncode == 0 and output and re.search(r"\d+\.\d+", output):
            # Must look like a Godot version string, not just any exe output.
            if "godot" in output.lower() or re.search(r"\b4\.\d+\b|\b3\.\d+\b", output):
                return output
            # Still accept version-like output (custom builds) but require digits.
            return output
    except (subprocess.SubprocessError, FileNotFoundError, OSError, PermissionError):
        pass
    return None


def _version_matches_target(version_str: str, target_version: str) -> bool:
    """Compare major.minor numerically (avoids '4.3' in '4.30' false positive)."""
    try:
        vm = re.search(r"(\d+)\.(\d+)", version_str)
        tm = re.search(r"(\d+)\.(\d+)", target_version)
        if not vm or not tm:
            return target_version in version_str
        return (int(vm.group(1)), int(vm.group(2))) == (int(tm.group(1)), int(tm.group(2)))
    except (ValueError, AttributeError):
        return target_version in version_str


def _is_foreign_os_path(path_str: str) -> bool:
    """True if path belongs to another OS (don't delete shared-config entries).

    - Windows-absolute (C:/, E drive, UNC) on non-Windows: exists() is always False
      on POSIX, and Mach-O validation can't run, so must skip, not remove.
    - .app bundle inner binary off-macOS: can't execute, so skip version check.
    """
    import platform as _plat
    from pathlib import PureWindowsPath

    try:
        if PureWindowsPath(path_str).is_absolute() and _plat.system() != "Windows":
            return True
    except (OSError, ValueError):
        pass
    if path_str.lower().endswith(".app") or "/contents/macos/" in path_str.lower():
        try:
            if _plat.system() != "Darwin":
                return True
        except (OSError, ValueError):
            pass
    return False


def sync_and_validate_saved_paths() -> None:
    """
    Pre-flight check: Validates currently saved paths and active path against disk.
    - Updates version string in config if binary was updated/changed.
    - Removes non-existent or invalid paths from savedGodotPaths.
    - Clears godotActivePath if the active binary is missing or invalid.
    - Skips (never deletes) entries belonging to another OS (shared config.json).
    """
    # Validate Active Path
    active_path = config.getGodotActivePath()
    if active_path:
        if _is_foreign_os_path(active_path):
            pass  # Keep shared-config entries for other OSes; don't clear.
        else:
            try:
                active_obj = Path(os.path.expandvars(os.path.expanduser(active_path)))
            except (OSError, RuntimeError):
                active_obj = Path(active_path)
            try:
                exists = active_obj.exists()
            except OSError:
                exists = False
            if not exists:
                config.setGodotActivePath("")
            else:
                active_exe = handle_macos_app_bundle(active_obj)
                if not validate_godot_binary(active_exe):
                    config.setGodotActivePath("")

    # Validate Saved Paths Collection
    saved_entries = config.getSavedGodotPaths()
    if not saved_entries:
        return

    # Iterate snapshot; batch removals to avoid N rewrites racing the menu loop.
    for entry in list(saved_entries):
        path_str = entry.get("path", "")
        if not path_str:
            continue
        if _is_foreign_os_path(path_str):
            continue

        path_obj: Path | None = None
        try:
            path_obj = Path(os.path.expandvars(os.path.expanduser(path_str)))
            exists = path_obj.exists()
        except OSError:
            exists = False
        if not exists or path_obj is None:
            config.removeSavedGodotPath(path_str)
            continue

        exe_path = handle_macos_app_bundle(path_obj)
        current_ver = validate_godot_binary(exe_path)

        if current_ver and current_ver != entry.get("version"):
            config.addSavedGodotPath(path_str, version=current_ver)
        elif not current_ver:
            config.removeSavedGodotPath(path_str)


def auto_detect_godot_paths() -> list[tuple[Path, str]]:
    """
    Scans system PATH, package managers (Flatpak/Snap), Steam libraries,
    and common user folders (~/Desktop, ~/Downloads, etc.) across OSs.
    """
    found_entries = []
    seen_paths = set()

    def _seen_key(p: Path) -> str:
        # Case-insensitive on Windows (C:\Godot vs c:\godot are one file);
        # case-sensitive elsewhere. Separators normalized for win paths.
        s = str(p)
        if platform.system() == "Windows" or s[1:2] == ":" or s.startswith("\\\\"):
            return s.replace("\\", "/").casefold()
        return s

    def add_if_godot(file_path: Path) -> None:
        """Keeps the file when `godot --version` answers."""
        try:
            # expanduser first so ~/Godot resolves; strict=False never raises on missing.
            expanded = Path(os.path.expandvars(os.path.expanduser(str(file_path))))
            resolved = expanded.resolve(strict=False)
            if resolved.exists() and _seen_key(resolved) not in seen_paths:
                exe = handle_macos_app_bundle(resolved)
                ver = validate_godot_binary(exe)
                if ver:
                    seen_paths.add(_seen_key(resolved))
                    seen_paths.add(_seen_key(exe))
                    found_entries.append((exe, ver))
        except (PermissionError, OSError, RuntimeError):
            pass

    for cmd in ["godot", "godot4", "Godot", "org.godotengine.Godot"]:
        path_str = shutil.which(cmd)
        if path_str:
            add_if_godot(Path(path_str))

    system = platform.system()
    home = Path.home()
    search_dirs = []

    if system == "Windows":
        local_app = os.environ.get("LOCALAPPDATA", "")
        sys_drive = os.environ.get("SystemDrive", "C:") or "C:"
        prog_files = os.environ.get("ProgramFiles", f"{sys_drive}/Program Files")
        prog_files_x86 = os.environ.get("ProgramFiles(x86)", f"{sys_drive}/Program Files (x86)")
        search_dirs.extend(
            [
                Path(f"{prog_files}"),
                Path(f"{prog_files_x86}"),
                Path(f"{sys_drive}/Godot"),
                Path(local_app) if local_app else Path.home() / "AppData" / "Local",
                Path(f"{prog_files_x86}/Steam/steamapps/common"),
                Path(f"{prog_files}/Steam/steamapps/common"),
            ]
        )
    elif system == "Darwin":
        search_dirs.extend(
            [
                Path("/Applications"),
                home / "Applications",
                home / "Library/Application Support/Steam/steamapps/common",
            ]
        )
    else:
        search_dirs.extend(
            [
                Path("/usr/bin"),
                Path("/usr/local/bin"),
                home / ".local/bin",
                Path("/opt"),
                Path("/snap/bin"),
                Path("/var/lib/flatpak/exports/bin"),
                home / ".local/share/flatpak/exports/bin",
                home / ".local/share/Steam/steamapps/common",
                home / ".steam/steam/steamapps/common",
            ]
        )

    user_folders = [
        home / "Desktop",
        home / "Downloads",
        home / "bin",
        home / "Godot",
        home / "Tools",
        home / "Development",
    ]
    for uf in user_folders:
        if uf.exists():
            search_dirs.append(uf)

    for search_dir in search_dirs:
        try:
            if not search_dir.exists():
                continue
        except OSError:
            continue

        try:
            if system == "Darwin":
                try:
                    apps = sorted(search_dir.glob("*.app"), key=lambda p: p.name.lower())
                except OSError:
                    apps = []
                for app in apps:
                    if GODOT_PATTERN.search(app.name):
                        add_if_godot(app)

            exe = find_godot_in_dir(search_dir)
            if exe:
                add_if_godot(exe)

            # Depth-2 scan, per-subdir errors isolated (one bad dir never skips rest).
            try:
                sub_dirs = sorted(
                    (d for d in search_dir.iterdir() if d.is_dir() and not d.name.startswith(".")),
                    key=lambda p: p.name.lower(),
                )
            except (PermissionError, OSError):
                continue
            for sub_dir in sub_dirs:
                try:
                    if system == "Darwin" and sub_dir.name.endswith(".app") and GODOT_PATTERN.search(sub_dir.name):
                        add_if_godot(sub_dir)
                    else:
                        sub_exe = find_godot_in_dir(sub_dir)
                        if sub_exe:
                            add_if_godot(sub_exe)
                except (PermissionError, OSError):
                    continue

        except (PermissionError, OSError):
            continue

    return found_entries


def add_custom_path_prompt() -> None:
    """Asks for a path, checks it, saves it."""
    print("\nPaste the file or folder path to your Godot Engine executable:")
    _raw = safe_input("> ")
    if _raw is None or not _raw.strip():
        return
    user_input = _raw.strip()

    path = normalize_path(user_input)
    try:
        exists = bool(path and path.exists())
    except OSError:
        exists = False
    if not path or not exists:
        print("\nError: Provided path does not exist on disk!")
        _ = safe_input("Press Enter to continue...")
        return

    resolved_path = handle_macos_app_bundle(path)

    try:
        is_dir = resolved_path.is_dir()
    except OSError:
        is_dir = False
    if is_dir:
        exe = find_godot_in_dir(resolved_path)
        if exe:
            resolved_path = exe
        else:
            print("\nError: No Godot executable found inside that directory.")
            _ = safe_input("Press Enter to continue...")
            return

    version_str = validate_godot_binary(resolved_path) or "Unknown Version"
    if version_str == "Unknown Version":
        print(f"\nWarning: '{resolved_path.name}' failed version validation (`--version`).")
        _c = safe_input("Save this path anyway? (y/n): ")
        if _c is None or _c.strip().lower() != "y":
            return
    else:
        print(f"\nValidated Godot Version: {version_str}")
        target_version = config.getGodotVersion()
        if not _version_matches_target(version_str, target_version):
            print(f"Warning: Executable version '{version_str}' does not match target version '{target_version}'.")

    path_str = str(resolved_path)
    config.addSavedGodotPath(path_str, version=version_str)

    if not config.getGodotActivePath():
        config.setGodotActivePath(path_str)
        print(f"\nSuccessfully added and set active Godot path: {path_str}")
    else:
        print(f"\nSuccessfully added path to saved list: {path_str}")

    _ = safe_input("Press Enter to continue...")


def run_auto_detection() -> None:
    """Scans common install spots and saves what it finds."""
    print("\nScanning system for Godot engine executables...")
    discovered = auto_detect_godot_paths()

    if not discovered:
        print("No Godot executables automatically discovered.")
    else:
        print(f"\nDiscovered {len(discovered)} Godot executable(s):")
        for exe, ver in sorted(discovered, key=lambda e: str(e[0]).lower()):
            path_str = str(exe)
            print(f"  • {path_str} ({ver})")
            config.addSavedGodotPath(path_str, version=ver)

        if not config.getGodotActivePath() and discovered:
            first_path = str(sorted(discovered, key=lambda e: str(e[0]).lower())[0][0])
            config.setGodotActivePath(first_path)
            print(f"\nAuto-selected active Godot path: {first_path}")

        print("\nDiscovered paths saved to configuration.")

    _ = safe_input("Press Enter to continue...")


def switch_path_prompt() -> None:
    """Lets you pick which saved path is active."""
    saved_entries = config.getSavedGodotPaths()
    if not saved_entries:
        print("\nNo saved paths available to switch to.")
        _ = safe_input("Press Enter to continue...")
        return

    print("\nSelect path number to activate:")
    for idx, entry in enumerate(saved_entries, start=1):
        p, v = entry["path"], entry["version"]
        is_active = " (Active)" if p == config.getGodotActivePath() else ""
        print(f"  [{idx}] {p} ({v}){is_active}")

    _c = safe_input("\nEnter number (or 'q' to cancel): ")
    if _c is None:
        return
    choice = _c.strip().lower()
    if choice == "q":
        return
    if choice.isdigit() and 1 <= int(choice) <= len(saved_entries):
        selected_path = saved_entries[int(choice) - 1]["path"]
        config.setGodotActivePath(selected_path)
        print(f"\nActive Godot path set to: {selected_path}")
        _ = safe_input("Press Enter to continue...")
    else:
        print("Invalid selection (out of range).")
        _ = safe_input("Press Enter to continue...")


def remove_path_prompt() -> None:
    """Lets you delete a saved path."""
    saved_entries = config.getSavedGodotPaths()
    if not saved_entries:
        print("\nNo saved paths to remove.")
        _ = safe_input("Press Enter to continue...")
        return

    print("\nSelect path number to REMOVE from saved collection:")
    for idx, entry in enumerate(saved_entries, start=1):
        is_active = " [CURRENTLY ACTIVE]" if entry["path"] == config.getGodotActivePath() else ""
        print(f"  [{idx}] {entry['path']} ({entry['version']}){is_active}")

    _c = safe_input("\nEnter number to remove (or 'q' to cancel): ")
    if _c is None:
        return
    choice = _c.strip().lower()
    if choice == "q":
        return
    if choice.isdigit() and 1 <= int(choice) <= len(saved_entries):
        target_remove = saved_entries[int(choice) - 1]["path"]
        config.removeSavedGodotPath(target_remove)
        print(f"\nRemoved path from collection: {target_remove}")
        _ = safe_input("Press Enter to continue...")
    else:
        print("Invalid selection (out of range).")
        _ = safe_input("Press Enter to continue...")


def select_godot_path() -> None:
    """Main menu loop for this tool."""
    while True:
        sync_and_validate_saved_paths()

        clear_screen()
        print("Godot Engine Path Switcher Tool by @realNikich\n")

        display_info()

        active_path = config.getGodotActivePath()
        saved_entries = config.getSavedGodotPaths()

        if not active_path:
            print("Active Godot Path: NONE (No valid Godot executable active)\n")
        else:
            print(f"Active Godot Path: '{active_path}'\n")

        print("Saved Godot Executables:")
        if not saved_entries:
            print("  (No saved paths yet)")
        else:
            for idx, entry in enumerate(saved_entries, start=1):
                p, v = entry["path"], entry["version"]
                is_active = " [ACTIVE]" if p == active_path else ""
                print(f"  [{idx}] {p} ({v}){is_active}")

        print("\nOptions:")
        print("  [a] Auto-detect Godot executables on system")
        print("  [p] Paste / add custom Godot path manually")
        print("  [s] Switch active Godot path")
        print("  [r] Remove a saved path")
        print("  [q] Quit")

        _c = safe_input("\nSelect option or path number: ")
        if _c is None:
            sys.exit(0)
        choice = _c.strip().lower()

        if choice == "q":
            sys.exit(0)
        elif choice == "a":
            run_auto_detection()
        elif choice == "p":
            add_custom_path_prompt()
        elif choice == "s":
            switch_path_prompt()
        elif choice == "r":
            remove_path_prompt()
        elif choice.isdigit() and 1 <= int(choice) <= len(saved_entries):
            selected_path = saved_entries[int(choice) - 1]["path"]
            config.setGodotActivePath(selected_path)
            print(f"\nActive Godot path set to: {selected_path}")
            _ = safe_input("Press Enter to continue...")
        elif choice == "":
            continue
        else:
            print("Invalid selection. Use a, p, s, r, q or a valid number.")
            _ = safe_input("Press Enter to continue...")


def _refresh_debugger_link() -> None:
    """Keep .godot-bin/ (the editor debug configurations' Godot) on the selection."""
    if not config.getGodotActivePath():
        return
    from tools.link_godot import link_godot

    target, how = link_godot(config.getGodotActivePath())
    if target is not None:
        print(f"Editor debuggers now start this Godot ({target.name}, {how}).")


if __name__ == "__main__":
    try:
        select_godot_path()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
    finally:
        # Every way out (q is a sys.exit) keeps the debuggers on the selection.
        _refresh_debugger_link()
