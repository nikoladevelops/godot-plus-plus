# GDExtension Setup and Template Manager by @realNikich
"""Main menu (setup.py): pick a category, run a tool. Run: python setup.py"""

from __future__ import annotations

import sys
from typing import Final, TypedDict

from tools.config_manager import config
from tools.file_utils import is_non_interactive, safe_input
from tools.scons_helpers import clear_screen, pause, run_tool_script


class Submenu(TypedDict):
    """One setup.py menu category: title plus (label, script) items."""

    title: str
    items: list[tuple[str, str]]


SUBMENUS: Final[dict[str, Submenu]] = {
    "1": {
        "title": "Godot Engine & Version Settings",
        "items": [
            ("Change Godot Target Version", "change_godot_target_version.py"),
            ("Select Godot Engine Executable Path", "select_godot_path.py"),
            ("Update godot_cpp Submodule To Latest", "update_godot_cpp.py"),
            ("Select Godot Project Folder", "select_godot_project.py"),
            ("Manage Extra Project Folders (builds are copied there too)", "manage_extra_folders.py"),
            ("Link The Selected Godot For Editor Debuggers (.godot-bin)", "link_godot.py"),
        ],
    },
    "2": {
        "title": "Plugin Configuration & Assets",
        "items": [
            ("Rename Plugin", "renaming.py"),
            ("Update Editor Node Icons", "update_icons.py"),
            ("Generate XML Documentation (regenerate, rebuild, verify in the editor)", "docs.py"),
        ],
    },
    "3": {
        "title": "Compilation & Build Settings",
        "items": [
            ("Compile Plugin Debug Build", "compile_debug_build.py"),
            ("Compile Plugin Release Build", "compile_release_build.py"),
            ("Build For Another Platform (web, Android, Windows, macOS...)", "build.py"),
            ("Check A Linux Build Runs On Other Machines (glibc, CPU level)", "check_binary.py"),
            (
                "Select Build Profile (none = whole Godot API; a profile only shrinks the binary)",
                "select_build_profile.py",
            ),  # noqa: E501
            ("Edit A Build Profile's Classes (does not select it)", "edit_build_profile.py"),
            ("Change LTO Mode For Release Builds", "change_lto_mode.py"),
            ("Toggle Editor Build Target", "toggle_editor_target.py"),
            ("Toggle Debug Symbols (Allows Attaching Debugger)", "toggle_debug_symbols.py"),
            ("Clean Compiled SCons Build Artifacts", "clean_build.py"),
        ],
    },
    "4": {
        "title": "Advanced & Workflow Options",
        "items": [
            ("Hot Reloading Options", "toggle_reloadable.py"),
            ("Export Local Plugin Zip Release (Ready For Godot Asset Store)", "export_plugin.py"),
            ("Export The Test Project Zip (Needs The Plugin Zip From The Option Above)", "export_test_project.py"),
            ("Export The Test Project For The Web And Open It In The Browser", "export_web.py"),
            ("Update This Template To The Newest Godot++ Version", "update_template.py"),
            ("Tutorials And Help With Godot C++", "tutorials.py"),
        ],
    },
}


def get_active_path_version() -> str:
    """Helper to find the version tag of the currently active Godot path."""
    import os as _os

    active_path = config.getGodotActivePath()
    if not active_path:
        return "None Set"

    saved_entries = config.getSavedGodotPaths()
    norm_active = _os.path.normcase(active_path)
    for entry in saved_entries:
        if _os.path.normcase(entry.get("path", "")) == norm_active:
            return entry.get("version", "Unknown")

    return "Unknown"


def display_dashboard_header() -> None:
    """Display comprehensive status header showing all configuration fields from config.json."""
    plugin_name = config.getPluginName()
    godot_version = config.getGodotVersion()
    godot_path = config.getGodotActivePath()
    project_folder = config.getGodotProjectFolder()
    build_profile = config.getSelectedBuildProfile()
    extension_api_path = config.getExtensionApiPath()
    lto_mode = config.getLtoMode()
    reloadable = config.getReloadable()
    editor_target_mode = config.getEditorTargetMode()
    debug_symbols = config.getDebugSymbols()
    active_version = get_active_path_version()
    saved_paths = config.getSavedGodotPaths()

    print("=" * 65)
    print(f" Godot++ Template Manager by @realNikich | Plugin: {plugin_name}")
    print("=" * 65)
    print(f"- Target Godot Version: {godot_version}")
    print(f"- Active Godot Path: {godot_path or 'NONE'} ({active_version})")
    print(f"- Saved Godot Paths Count: {len(saved_paths)}")
    print(f"- Godot Project Folder: {project_folder or 'NONE'}")
    print(f"- Selected Build Profile: {build_profile or 'NONE'}")
    print(f"- Godot API (follows the target version): {extension_api_path or 'NONE'}")
    print(f"- LTO Mode: {lto_mode}")
    print(f"- Editor Target Mode: {editor_target_mode}")
    print(f"- Hot Reload Status (reloadable): {'Enabled' if reloadable else 'Disabled'}")
    print(f"- Debug Symbols: {debug_symbols.upper()}")
    print("=" * 65 + "\n")


def run_quick_setup_wizard() -> None:
    """Walks the user through the standard first-time setup sequence step-by-step."""
    clear_screen()
    print("=" * 65)
    print(" Godot++ Quick Setup Wizard")
    print("=" * 65)
    print("This wizard will guide you through setting up your project for the first time:")
    print("  1. Update godot-cpp submodule")
    print("  2. Set your target Godot version, along with new build profile")
    print("  3. Select your Godot Engine Executable Path")
    print("  4. Select your Godot Project (Game) Folder")
    print("  5. Rename your plugin")
    print("  6. Compile your first Debug build")
    print("-" * 65)

    answer = safe_input("Do you want to start the quick setup wizard now? (y/q to quit): ")
    if answer is None:
        print("\nWizard cancelled.")
        return
    proceed = answer.strip().lower()
    if proceed in ("q", "n", "no"):
        print("Wizard cancelled.")
        return
    if proceed not in ("", "y", "yes"):
        print("Wizard cancelled (enter 'y' or press Enter to start).")
        return

    steps = [
        ("Updating godot-cpp submodule...", "update_godot_cpp.py"),
        ("Setting Godot Target Version...", "change_godot_target_version.py"),
        ("Selecting Godot Engine Executable Path...", "select_godot_path.py"),
        ("Selecting Godot Project Folder...", "select_godot_project.py"),
        ("Renaming Plugin...", "renaming.py"),
        ("Compiling Initial Debug Build...", "compile_debug_build.py"),
    ]

    for idx, (desc, script) in enumerate(steps, start=1):
        clear_screen()
        print(f"[Quick Setup Wizard {idx}/{len(steps)}] -> {desc}\n" + "-" * 50)
        rc = run_tool_script(script)
        if rc != 0:
            print(f"\nWizard stopped at step {idx}/{len(steps)} ({script}, exit {rc}).")
            print("Fix the error above or re-run the wizard later.")
            pause("Press Enter to return to the main menu...")
            return

    clear_screen()
    print("=" * 65)
    print(" Quick Setup Wizard Completed Successfully!")
    print("Your C++ GDExtension template is fully configured and ready for development.")
    print("=" * 65)
    pause("Press Enter to return to the main menu...")


def display_main_menu() -> None:
    """Display the main submenu categories and quick setup option."""
    display_dashboard_header()
    print("Main Menu Categories:")
    print("  [0] Easy Setup (recommended): finds everything, builds and tests in one go")
    print("  [c] Custom Setup Wizard: choose every step yourself")
    for key, submenu in SUBMENUS.items():
        print(f"  [{key}] {submenu['title']}")
    print("\nEnter category number, or 'q' to quit: ")


def display_submenu(category_key: str) -> None:
    """Display options inside a specific submenu category."""
    submenu = SUBMENUS[category_key]

    while True:
        clear_screen()
        display_dashboard_header()

        print(f"Submenu: {submenu['title']}")
        print("-" * 50)

        items = submenu["items"]
        for idx, (title, _) in enumerate(items, start=1):
            print(f"  {idx}. {title}")

        print("  q. Back to Main Menu")
        print("-" * 50)

        answer = safe_input("Select an option: ")
        if answer is None:
            break
        user_input = answer.strip().lower()

        if user_input == "q":
            break

        if user_input.isdigit() and 1 <= int(user_input) <= len(items):
            _, script_filename = items[int(user_input) - 1]
            run_tool_script(script_filename)
        else:
            print("Invalid choice. Please enter a valid number or 'q' to go back.")
            pause()


def main() -> None:
    """Main loop to display categories and handle user input."""
    while True:
        config.reload()
        clear_screen()
        display_main_menu()

        answer = safe_input()
        if answer is None:
            if is_non_interactive():
                print("\nNo terminal: the menu needs one. Run a command instead (python setup.py --help).")
            print("\nQuitting...")
            sys.exit(0)
        user_input = answer.strip().lower()

        if user_input == "q":
            print("Quitting...")
            sys.exit(0)

        if user_input == "0":
            run_tool_script("easy_setup.py")
            pause()
        elif user_input == "c":
            run_quick_setup_wizard()
        elif user_input in SUBMENUS:
            display_submenu(user_input)
        else:
            print("Invalid category selection. Please try again.")
            pause()


# Non-interactive commands (CI, scripts, AI agents): the same tool scripts the
# menu runs, arguments passed through, prompts off (GODOTPP_NONINTERACTIVE=1).
CLI_COMMANDS: Final[dict[str, tuple[str, str]]] = {
    "api": ("api_lookup.py", "the real Godot API of your target version: api Node2D, api --search mouse"),
    "new-class": ("new_class.py", "write, register and test a new C++ class: new-class Weapon --base Resource"),
    "versions": (
        "godot_versions.py",
        "the tool versions per Godot version (Emscripten, NDK, JDK, GUT, macOS/iOS minimums)",
    ),
    "doctor": ("doctor.py", "what is installed and missing, with the fix for each (--platform web|android|...|all)"),
    "easy-setup": (
        "easy_setup.py",
        "fresh clone -> configured, built and tested (finds Godot, newest stable godot-cpp)",
    ),  # noqa: E501
    "build": ("build.py", "build for any platform: --release, --platform web|android|..., --arch, --debug-symbols"),
    "build-web": ("build.py", "debug web build (checks the Emscripten version Godot needs; --threads no, --release)"),
    "build-debug": ("compile_debug_build.py", "compile the debug library (editor + tests)"),
    "build-release": ("compile_release_build.py", "compile the release library (shipped games)"),
    "export-web": ("export_web.py", "export test_project for the web (preset with GDExtension support), then serve it"),
    "serve-web": ("serve_web.py", "serve a web export with the COOP/COEP headers threads need, open the browser"),
    "editor": ("run_godot.py", "open test_project in the Godot editor (prints the pid for a debugger)"),
    "run": ("run_godot.py", "run test_project's main scene, the game (prints the pid for a debugger)"),
    "test": ("run_tests.py", "run the GUT suites headless, leak-checked (--suite <x>, --full, --list...)"),
    "test-tools": ("tests/run_tool_tests.py", "the template's own tool tests (python unittest, any OS)"),
    "install-templates": (
        "export_templates.py",
        "install Godot's export templates for some platforms only (linux web ...)",
    ),
    "load-check": ("load_check.py", "prove Godot loads the plugin and calls it (editor, game, --export <preset>)"),
    "install-gut": ("gut_versions.py", "install the GUT release that runs on your Godot (--godot 4.5, --check)"),
    "self-test": ("run_tests.py", "prove the test harness still catches failures and leaks"),
    "release-tests": ("run_release_tests.py", "run the suites against the release library (Linux)"),
    "editor-smoke": ("run_editor_smoke.py", "run the @tool probes in a headless editor"),
    "probe": ("probe.py", "ask the engine and the built plugin: probe.py -c 'probe(\"x\", 1 + 1)'"),
    "sanitize": ("run_sanitizer_tests.py", "the suites under ASan + UBSan (Linux, GCC/Clang)"),
    "format": ("format_code.py", "clang-format src/ (--check to only verify)"),
    "portability": ("check_portability.py", "what only MSVC / Clang reject, caught on any OS"),
    "docs": (
        "docs.py",
        "class reference: build, regenerate doc_classes/, list undocumented, rebuild, verify (--check)",
    ),  # noqa: E501
    "link-godot": ("link_godot.py", "give the selected Godot a stable path (.godot-bin/) for the editor debuggers"),
    "update-template": ("update_template.py", "update the template's tools to the newest Godot++ (your code is kept)"),
    "check-binary": ("check_binary.py", "will a built Linux library run on other machines? (glibc + CPU level)"),
    "rename": ("renaming.py", "rename the plugin everywhere: python setup.py rename my_plugin"),
    "target": (
        "change_godot_target_version.py",
        "the oldest Godot your plugin supports: target 4.5 (no version: pick from a list)",
    ),
    "update-icons": ("update_icons.py", "copy icons/*.svg into the addon and the [icons] block of the manifest"),
    "export": ("export_plugin.py", "zip bin/ + manifest + icons into releases/<name>.zip (Asset Library ready)"),
    "export-test-project": (
        "export_test_project.py",
        "zip the test project with releases/<name>.zip's addon in it (open it in Godot and try the plugin)",
    ),
    "sync": ("sync_project_folders.py", "copy the built addon into the extra project folders"),
    "editor-configs": ("editor_configs.py", "(re)write the VS Code / Zed / Rider build and debug buttons (--check)"),
}

# `check`: every local gate in order, stopping at the first failure.
CHECK_STEPS: Final[list[tuple[str, list[str]]]] = [
    ("tests/run_tool_tests.py", []),
    ("editor_configs.py", ["--check"]),
    ("format_code.py", ["--check"]),
    ("check_portability.py", []),
    ("compile_debug_build.py", []),
    ("run_tests.py", ["--self-test"]),
    ("run_tests.py", []),
    ("run_editor_smoke.py", []),
    ("load_check.py", []),
]


def print_cli_help() -> None:
    print("Usage: python setup.py [command] [arguments]   (no command = the interactive menu)\n")
    for name, (_, text) in CLI_COMMANDS.items():
        print(f"  {name:<14} {text}")
    print(f"  {'check':<14} every local gate: format, portability, build, self-test, suites, editor smoke, load check")


# Arguments of the commands whose tool has no argument parser of its own.
COMMAND_USAGE: Final[dict[str, str]] = {"rename": " <new_name>", "target": " [4.5]"}


def tool_has_options(script: str) -> bool:
    """True when the tool parses its own arguments (argparse answers --help itself)."""
    from pathlib import Path as _Path

    path = _Path(__file__).resolve().parent / "tools" / script
    try:
        return "argparse.ArgumentParser" in path.read_text(encoding="utf-8")
    except OSError:
        return False


def run_cli(args: list[str]) -> int:
    import os as _os

    _os.environ["GODOTPP_NONINTERACTIVE"] = "1"
    command, rest = args[0], args[1:]
    if command in ("-h", "--help", "help"):
        print_cli_help()
        return 0
    if command == "check" and ("-h" in rest or "--help" in rest):
        print("python setup.py check\n\n  every local gate in order, stopping at the first failure:")
        for script, step_args in CHECK_STEPS:
            print(f"    {script} {' '.join(step_args)}".rstrip())
        return 0
    if command == "check":
        for script, step_args in CHECK_STEPS:
            print(f"\n=== {script} {' '.join(step_args)}".rstrip())
            rc = run_tool_script(script, step_args)
            if rc != 0:
                print(f"\ncheck FAILED at {script} (exit {rc}).")
                return rc
        print("\ncheck: ALL GATES GREEN")
        return 0
    if command not in CLI_COMMANDS:
        print(f"Unknown command '{command}'.\n")
        print_cli_help()
        return 2
    script = CLI_COMMANDS[command][0]
    if ("-h" in rest or "--help" in rest) and not tool_has_options(script):
        # A tool without an argument parser would take --help as an argument (rename
        # --help once renamed the plugin to "help") or simply run: describe it instead.
        print(f"python setup.py {command}{COMMAND_USAGE.get(command, '')}\n\n  {CLI_COMMANDS[command][1]}")
        print("\n  It takes no other options." if command not in COMMAND_USAGE else "")
        return 0
    if command == "self-test":
        rest = ["--self-test", *rest]
    if command in ("update-icons", "export"):
        rest = ["--yes", *rest]
    if command == "editor":
        rest = ["--editor", *rest]
    if command == "build-web":
        rest = ["--platform", "web", *rest]
    return run_tool_script(script, rest)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        sys.exit(run_cli(sys.argv[1:]))
    try:
        main()
    except (KeyboardInterrupt, EOFError):
        print("\nQuitting...")
        sys.exit(0)
