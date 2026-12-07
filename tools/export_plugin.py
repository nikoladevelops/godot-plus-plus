"""Zips bin/ + manifest + icons into releases/. Run: python tools/export_plugin.py"""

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
from tools.file_utils import robust_copytree, robust_rmtree
from tools.paths import ICONS_SOURCE_DIR, PROJECT_ROOT, sanitize_plugin_name, get_gdextension_file_path
from tools.scons_helpers import clear_screen
from tools.gdextension_file_helper import set_reloadable


def package_plugin_release() -> None:
    """Copies bin/ + manifest + icons into releases/<name>.zip."""
    # Sanitized: matches get_plugin_dir()/get_gdextension_file_path() so a
    # hand-edited config ("My Plugin!") can't desync the zip from the project.
    plugin_name = sanitize_plugin_name(config.getPluginName())
    releases_dir = PROJECT_ROOT / "releases"

    # Staging structure paths
    staging_addons_dir = releases_dir / "addons"
    plugin_target_dir = staging_addons_dir / plugin_name

    print(f"Preparing Godot Asset Library release package for '{plugin_name}'...\n")

    # Handle releases directory setup (clean old files/zips)
    if releases_dir.exists():
        print("Cleaning previous releases directory contents...")
        try:
            if releases_dir.is_symlink():
                releases_dir.unlink()
            else:
                robust_rmtree(releases_dir)
        except OSError as e:
            print(
                f"Error: Could not clear previous releases folder: {e}. Check the folder is not open in Explorer or locked by another program.",  # noqa: E501
                file=sys.stderr,
            )  # noqa: E501
            sys.exit(1)

    try:
        releases_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"Error: Could not create releases dir {releases_dir}: {e}", file=sys.stderr)
        sys.exit(1)

    # Create the exact plugin addon folder layout required by Godot Asset Store
    # Structure: releases/addons/<plugin_name>/
    try:
        plugin_target_dir.mkdir(parents=True, exist_ok=True)
    except OSError as e:
        print(f"Error: Could not create staging dir: {e}", file=sys.stderr)
        sys.exit(1)

    # Copy root bin/ folder into plugin directory
    root_bin_dir = PROJECT_ROOT / "bin"
    try:
        has_bins = root_bin_dir.is_dir() and any(root_bin_dir.iterdir())
    except OSError:
        has_bins = False
    if root_bin_dir.exists() and root_bin_dir.is_dir():
        # Linux libraries built on a distribution for newer CPUs or with a newer
        # glibc do not run on players' machines (tools/check_binary.py).
        linux_libs = sorted((root_bin_dir / "linux").glob("*.so"))
        if linux_libs and sys.platform.startswith("linux"):
            from tools.check_binary import main as check_binary

            check_binary([str(p) for p in linux_libs])
        print("Copying compiled bin/ directory...")
        try:
            robust_copytree(root_bin_dir, plugin_target_dir / "bin")
        except OSError as e:
            print(f"Error: Could not copy bin/: {e}", file=sys.stderr)
            sys.exit(1)
        if not has_bins:
            print("Error: bin/ exists but is empty. Compile the plugin before packaging.", file=sys.stderr)
            sys.exit(1)
    else:
        print("Error: Root bin/ directory not found! Compile the plugin before packaging.", file=sys.stderr)
        sys.exit(1)

    # Copy icons/ folder into plugin directory (if it exists)
    if ICONS_SOURCE_DIR.exists() and ICONS_SOURCE_DIR.is_dir():
        print("Copying icons/ directory...")
        try:
            robust_copytree(ICONS_SOURCE_DIR, plugin_target_dir / "icons")
        except OSError as e:
            print(f"Warning: Could not copy icons/: {e}", file=sys.stderr)

    # Copy the master .gdextension file from the project root into the plugin directory
    root_gdextension_path = get_gdextension_file_path()
    if root_gdextension_path.exists():
        print(f"Copying manifest file: {root_gdextension_path.name}")
        try:
            shutil.copy2(root_gdextension_path, plugin_target_dir / root_gdextension_path.name)
        except OSError as e:
            print(f"Error: Could not copy manifest: {e}", file=sys.stderr)
            sys.exit(1)
        # A shipped plugin never hot-reloads: a GDExtension hot reload at an
        # editor's first launch of a fresh project corrupted the heap
        # (BlastBullets2D measured 5 of 20 launches aborting, 0 of 20 without).
        # Hot reload stays a local opt-in for C++ iteration (toggle_reloadable.py).
        set_reloadable(False, plugin_target_dir / root_gdextension_path.name, sync=False)
    else:
        print(f"Error: Master .gdextension file not found at {root_gdextension_path}", file=sys.stderr)
        sys.exit(1)

    # Safely copy README/LICENSE variants: deterministic (sorted) + exact-name match
    # (avoids readme_backup.txt, non-deterministic iterdir order across OS).
    def _copy_first_match(prefixes: tuple[str, ...], label: str) -> bool:
        """Copies the first README/LICENSE match found."""
        try:
            candidates = sorted(
                (p for p in PROJECT_ROOT.iterdir() if p.is_file() and p.name.lower() in prefixes),
                key=lambda p: p.name.lower(),
            )
        except OSError as e:
            print(f"Warning: could not list project root for {label}: {e}", file=sys.stderr)
            return False
        # Fallback: startswith match excluding backup/tmp files.
        if not candidates:
            try:
                fallbacks = sorted(
                    (
                        p
                        for p in PROJECT_ROOT.iterdir()
                        if p.is_file()
                        and p.name.lower().startswith(label.lower())
                        and "backup" not in p.name.lower()
                        and "tmp" not in p.name.lower()
                    ),
                    key=lambda p: p.name.lower(),
                )
            except OSError:
                fallbacks = []
            candidates = fallbacks[:1]
        if not candidates:
            return False
        src = candidates[0]
        try:
            shutil.copy2(src, plugin_target_dir / src.name)
            print(f"Copying {label.lower()}: {src.name}")
        except OSError as e:
            print(f"Warning: Could not copy {src.name}: {e}", file=sys.stderr)
            return False
        return True

    if not _copy_first_match(("readme", "readme.md", "readme.txt", "readme.rst"), "README"):
        print("Note: No README file found in project root (skipping).")

    if not _copy_first_match(("license", "license.md", "license.txt", "licence", "licence.md"), "LICENSE"):
        print("Note: No LICENSE file found in project root (skipping).")

    # Create the archive zip file named after the plugin inside releases/ root
    zip_output_base = releases_dir / plugin_name
    print(f"\nCompressing staging files into '{plugin_name}.zip'...")

    # shutil.make_archive creates <base_name>.zip using the directory specified under root_dir
    shutil.make_archive(base_name=str(zip_output_base), format="zip", root_dir=str(releases_dir), base_dir="addons")

    # Clean up staging folders (addons/ layout) leaving only the final .zip archive
    print("Cleaning up temporary staging directories...")
    if staging_addons_dir.exists():
        try:
            robust_rmtree(staging_addons_dir)
        except OSError as e:
            print(f"Warning: Could not clean staging dir (locked?): {e}", file=sys.stderr)

    print("\n" + "=" * 50)
    print("[SUCCESS] Release package created successfully!")
    print(f"Location: {releases_dir / f'{plugin_name}.zip'}")
    print("=" * 50)


if __name__ == "__main__":
    from tools.file_utils import safe_input as _safe

    clear_screen()
    print("GDExtension Export Local Plugin Zip Tool by @realNikich\n")
    print("This utility bundles your local build binaries, icons, README, LICENSE, and .gdextension")
    print("manifest into a clean zip archive, ready for local distribution or deployment.\n")
    print("Tip: While GitHub Actions remains the best approach for multi-platform releases,")
    print("this tool gives you full local control.\n")
    print("Note: If you are on Windows, cross-compiling for Linux (via WSL), Web (via Emscripten),")
    print("and Android is entirely feasible with the proper toolchains installed.")
    print("(macOS and iOS targets will still require an Apple host or CI/CD workflow).\n")
    print("With the right setup, local packaging becomes a powerful workflow shortcut.")
    print("-" * 50 + "\n")
    # `python setup.py export` passes --yes (scripts, agents); the menu asks.
    _raw = "" if "--yes" in sys.argv else _safe("Press Enter to package release, or type 'q' to quit: ")
    if _raw is None:
        print("\nCancelled (no input).")
        sys.exit(0)
    choice = _raw.strip().lower()
    if choice == "q":
        print("Quitting...")
        sys.exit(0)

    try:
        package_plugin_release()
    except (OSError, RuntimeError, ValueError) as e:
        print(f"\nError packaging release: {e}", file=sys.stderr)
        sys.exit(1)
    _ = _safe("\nPress Enter to continue...")
