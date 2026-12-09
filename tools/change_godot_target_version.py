"""Switches the Godot target version + API file.

    python setup.py target            # pick from a list (the menu's Change Godot Target Version)
    python setup.py target 4.5        # no prompts: the plugin then loads in Godot 4.5 and every newer Godot

The target is the OLDEST Godot your plugin supports: godot-cpp compiles against that API, the
manifest's compatibility_minimum says so, and CI tests from it up to the newest Godot."""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import json
from typing import Any

from tools.config_manager import config
from tools.file_utils import safe_input
from tools.gdextension_file_helper import set_compatibility_minimum
from tools.paths import GDEXTENSION_APIS_PATH, PROJECT_ROOT
from tools.scons_helpers import run_scons_clean, run_tool_script


def discover_extension_apis() -> list[dict[str, Any]]:
    """
    Scans GDEXTENSION_APIS_PATH for files starting with 'extension_api' and ending in '.json'.
    Reads each file to extract 'version_major' and 'version_minor'.

    Returns a sorted list of dictionaries containing version info and file paths.
    """
    if not GDEXTENSION_APIS_PATH.exists():
        print(f"Error: Path does not exist: {GDEXTENSION_APIS_PATH}", file=sys.stderr)
        sys.exit(1)

    available_versions = []

    # Find all extension_api*.json files inside the directory (case-insensitive).
    try:
        low = sorted(GDEXTENSION_APIS_PATH.glob("extension_api*.json"), key=lambda p: p.name.lower())
        high = sorted(GDEXTENSION_APIS_PATH.glob("extension_api*.JSON"), key=lambda p: p.name.lower())
        candidates = low + [p for p in high if p not in low]
    except OSError as e:
        print(f"Error listing API dir: {e}", file=sys.stderr)
        sys.exit(1)
    for file_path in candidates:
        try:
            with open(file_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            if not isinstance(data, dict):
                print(f"Warning: Skipping {file_path.name}: top-level JSON is not an object.", file=sys.stderr)
                continue

            # Extract header version data safely
            header = data.get("header", {})
            major = header.get("version_major")
            minor = header.get("version_minor")

            # Fallback: Check root dict if not nested inside 'header'
            if major is None:
                major = data.get("version_major")
                minor = data.get("version_minor")

            if major is not None and minor is not None:
                try:
                    major_i = int(major)
                    minor_i = int(minor)
                except (ValueError, TypeError):
                    print(  # noqa: E501
                        f"Warning: Skipping {file_path.name}: non-numeric version {major!r}.{minor!r}",
                        file=sys.stderr,
                    )
                    continue
                version_str = f"{major_i}.{minor_i}"

                # Compute path relative to PROJECT_ROOT
                try:
                    relative_path = file_path.relative_to(PROJECT_ROOT).as_posix()
                except ValueError:
                    # Fallback to as_posix string if not under PROJECT_ROOT
                    relative_path = file_path.as_posix()

                available_versions.append(
                    {
                        "version": version_str,
                        "major": major_i,
                        "minor": minor_i,
                        "file_name": file_path.name,
                        "path": file_path,
                        "relative_path": relative_path,
                    }
                )
        except (json.JSONDecodeError, OSError, UnicodeDecodeError) as e:
            print(f"Warning: Failed to read {file_path.name}: {e}", file=sys.stderr)

    # Sort versions (numeric, never mixed int/str TypeError).
    try:
        available_versions.sort(key=lambda x: (int(x["major"]), int(x["minor"])), reverse=True)
    except (ValueError, TypeError, KeyError):
        available_versions.sort(key=lambda x: str(x.get("version", "")), reverse=True)
    return available_versions


def select_godot_target_version() -> None:
    """Lists API versions, saves your pick, cleans + rebuilds the profile."""
    print("Tool For Switching Godot Target Version By @realNikich\n")

    versions = discover_extension_apis()

    if not versions:
        print(f"No valid extension_api JSON files found in {GDEXTENSION_APIS_PATH}", file=sys.stderr)
        sys.exit(1)

    current_config_version = config.getGodotVersion()
    print(f"Current Godot Target Version: {current_config_version}\n")
    print("Available API versions found:")

    for idx, item in enumerate(versions, start=1):
        is_current = " (Current)" if item["version"] == current_config_version else ""
        print(f"  [{idx}] Godot {item['version']} ({item['file_name']}){is_current}")

    print("  [q] Quit without changing")
    print(
        "\nWarning: After changing the Godot target version, you need to recompile your code for the changes to take effect.\n"  # noqa: E501
    )

    while True:
        _u = safe_input("\nSelect a version number or 'q' to quit: ")
        if _u is None:
            print("\nCancelled (no input).")
            sys.exit(0)
        user_input = _u.strip().lower()

        if user_input == "q":
            print("Operation cancelled. Exiting...")
            sys.exit(0)

        if user_input.isdigit():
            choice_num = int(user_input)
            if 1 <= choice_num <= len(versions):
                selected = versions[choice_num - 1]

                # Save version and relative API path in config.json.
                # Snapshot first: a failure halfway must not leave a
                # version pointing at the previous version's API file.
                prev_version = config.getGodotVersion()
                prev_api_path = config.getExtensionApiPath()
                try:
                    config.setGodotVersion(selected["version"])
                    config.setExtensionApiPath(selected["relative_path"])
                except ValueError as e:
                    print(f"\nError: invalid discovered version data: {e}", file=sys.stderr)
                    try:
                        config.setGodotVersion(prev_version)
                        config.setExtensionApiPath(prev_api_path)
                    except ValueError:
                        pass
                    _ = safe_input("\nPress Enter to continue...")
                    sys.exit(1)

                # Update .gdextension compatibility minimum (guard missing manifest).
                try:
                    set_compatibility_minimum(selected["version"])
                except (FileNotFoundError, OSError, UnicodeDecodeError, ValueError) as e:
                    print(f"Warning: {e} (continuing; sync will recreate on next build).", file=sys.stderr)

                # Clear all old cache (warn, don't mask: stale objects break version switches).
                if run_scons_clean() != 0:
                    print("Warning: SCons clean failed; stale objects may linger.", file=sys.stderr)

                # Run edit build profile script (since a new godot target version was selected the Godot API will be different)  # noqa: E501
                if run_tool_script("edit_build_profile.py") != 0:
                    print("Warning: build-profile step did not complete.", file=sys.stderr)

                print(f"\nSuccessfully updated to Godot Version {selected['version']}!")
                print(f"Active API Path: {selected['relative_path']}")
                from tools.gut_versions import retarget_note

                note = retarget_note(selected["version"])
                if note:
                    print(note)
                print("Please recompile for changes to take effect..")
                _ = safe_input("\nPress Enter to continue...")
                break
            print(f"Invalid number! Enter 1-{len(versions)}, or 'q'.")
        else:
            print(f"Invalid selection! Please enter a number between 1 and {len(versions)}, or 'q'.")


def set_target(version: str) -> int:
    """No prompts: targets the API of Godot `version` (major.minor) and cleans the old objects."""
    versions = discover_extension_apis()
    match = [v for v in versions if v["version"] == version.strip()]
    if not match:
        known = ", ".join(v["version"] for v in versions)
        print(f"godot-cpp has no Godot {version} API (it has: {known}).", file=sys.stderr)
        return 1
    selected = match[0]
    config.setGodotVersion(selected["version"])
    config.setExtensionApiPath(selected["relative_path"])
    set_compatibility_minimum(selected["version"])
    if run_scons_clean(quiet=True) != 0:
        print("Warning: SCons clean failed; stale objects may linger.", file=sys.stderr)
    print(f"Target: Godot {selected['version']} ({selected['relative_path']}); compatibility_minimum updated.")
    from tools.godot_versions import row_for

    row = row_for(selected["version"])
    if row is not None:
        print(
            f"Its tools (tools/godot_versions.py): Emscripten {row.emscripten}, Android NDK {row.android_ndk_release}, "
            f"JDK {row.jdk}, macOS {row.macos_min}+, iOS {row.ios_min}+. CI reads the same table."
        )
    from tools.gut_versions import retarget_note

    note = retarget_note(selected["version"])
    if note:
        print(note)
    if config.getSelectedBuildProfile() not in ("", "none"):
        print("A build profile is selected: regenerate it for the new API (python setup.py > Edit Build Profile).")
    print("Rebuild now: python setup.py build-debug, then python setup.py check.")
    return 0


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(set_target(sys.argv[1]))
    try:
        select_godot_target_version()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(0)
