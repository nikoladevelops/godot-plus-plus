"""Picks which build profile SCons uses. Run: python tools/select_build_profile.py"""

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
from tools.paths import BUILD_PROFILES_DIR
from tools.scons_helpers import clear_screen, run_scons_clean


def select_build_profile() -> None:
    """Lists build_profiles/*.json and saves your pick."""
    clear_screen()
    print("Select Build Profile Tool by @realNikich\n")

    print("-" * 75)
    print("ABOUT BUILD PROFILES & BEST PRACTICES:")
    print("-" * 75)
    print("• compilation Speed:")
    print("  Build profiles dramatically speed up compile times by stripping out unused Godot")
    print("  classes from the binding headers. If a profile is inaccurate, you can edit it manually.")
    print()
    print("• Recommended Workflow:")
    print("  1. Early Development: [0] None (the whole Godot API: no class is ever missing).")
    print("  2. Project Completion: Switch to a 'Custom Profile' (auto-detection). This generates")
    print("     the leanest possible binary and saves huge CI/CD build time in GitHub Actions.")
    print()
    print("• IntelliSense & Auto-Completion Warning:")
    print("  Do NOT use auto-detected Custom Profiles when starting a fresh project with no code.")
    print("  Because unused classes are stripped out, your IDE's IntelliSense will not see them,")
    print("  preventing you from auto-completing classes you haven't written yet.")
    print()
    print("• Target Version Warning:")
    print("  Whenever you switch your Godot target version, ALWAYS update/regenerate your build")
    print("  profiles! Godot frequently adds new classes or removes deprecated ones between releases.")
    print("-" * 75 + "\n")

    try:
        BUILD_PROFILES_DIR.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"Error: Could not create build profiles dir: {e}", file=sys.stderr)
        _ = safe_input("\nPress Enter to continue...")
        return

    current_profile = config.getSelectedBuildProfile()
    print("Please Select The New Build Profile")
    print(f"Currently Active Build Profile: {current_profile}\n")

    try:
        # Case-insensitive discovery: Linux misses *.JSON, Windows finds it.
        lower = sorted(BUILD_PROFILES_DIR.glob("*.json"), key=lambda p: p.name.lower())
        upper = sorted(BUILD_PROFILES_DIR.glob("*.JSON"), key=lambda p: p.name.lower())
        seen: set[str] = set()
        profiles = []
        for p in lower + upper:
            try:
                key = str(p.resolve()).lower()
            except OSError:
                key = p.name.lower()
            if key not in seen:
                seen.add(key)
                profiles.append(p)
        profiles.sort(key=lambda p: p.name.lower())
    except OSError as e:
        print(f"Error listing profiles: {e}", file=sys.stderr)
        _ = safe_input("\nPress Enter to continue...")
        return

    print("Which Build Profile Do You Want To Use?")
    print("  [0] None (Include all Godot classes - no profile)")

    for idx, prof in enumerate(profiles, start=1):
        is_current = " (Active)" if prof.name == current_profile else ""
        print(f"  [{idx}] {prof.name}{is_current}")

    print("  [q] Quit without changing\n")

    while True:
        _u = safe_input("Select a build profile or 'q': ")
        if _u is None:
            print("\nCancelled (no input).")
            sys.exit(0)
        user_input = _u.strip().lower()

        if user_input == "q":
            print("Operation cancelled.")
            sys.exit(0)

        if user_input == "0":
            config.setSelectedBuildProfile("none")
            print("\nBuild Profile set to: None (all classes enabled).")
            if run_scons_clean() != 0:
                print("Warning: SCons clean failed; stale objects may linger.", file=sys.stderr)
            _ = safe_input("\nPress Enter to continue...")
            return

        if user_input.isdigit():
            choice_num = int(user_input)
            if 1 <= choice_num <= len(profiles):
                selected_file = profiles[choice_num - 1]
                # Validate JSON before accepting (fail fast, not deep in SCons).
                try:
                    import json as _json

                    _json.loads(selected_file.read_text(encoding="utf-8"))
                except (OSError, UnicodeDecodeError, ValueError) as e:
                    print(f"\nError: profile {selected_file.name} is corrupt: {e}", file=sys.stderr)
                    _ = safe_input("\nPress Enter to continue...")
                    sys.exit(1)
                config.setSelectedBuildProfile(selected_file.name)

                print(f"\nSuccessfully selected Build Profile: {selected_file.name}")
                if run_scons_clean() != 0:
                    print("Warning: SCons clean failed; stale objects may linger.", file=sys.stderr)
                print("Please recompile your project for the profile changes to take effect.")
                _ = safe_input("\nPress Enter to continue...")
                return
            print(f"Invalid number! Enter 0-{len(profiles)}, or 'q'.")
            continue

        print(f"Invalid selection! Enter a number between 0 and {len(profiles)}, or 'q'.")


if __name__ == "__main__":
    try:
        select_build_profile()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(0)
