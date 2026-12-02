"""Generates editor XML docs via Godot --doctool. Run: python tools/generate_xml_docs.py"""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

import subprocess

from tools.config_manager import config
from tools.file_utils import is_non_interactive, quote_cmd, safe_input
from tools.paths import DOCS_SOURCE_DIR, PROJECT_ROOT, get_godot_project_dir
from tools.scons_helpers import clear_screen

TOOL_HEADER = "Tool For Generating XML Editor Documentation By @realNikich"
GODOT_DOCS_URL = "https://docs.godotengine.org/en/stable/tutorials/scripting/cpp/gdextension_docs_system.html"


def print_header() -> None:
    """Display the tool's header and instructions."""
    print(f"\n{'=' * 80}")
    print(f"{TOOL_HEADER:^80}")
    print(f"{'=' * 80}")
    print("This tool generates XML documentation for your GDExtension plugin.")


def display_warning() -> None:
    """Display warnings about requirements for generating documentation and handle prompt cancellation."""
    project_dir = get_godot_project_dir()
    print(f"\n{'!' * 80}")
    print("IMPORTANT WORKFLOW INSTRUCTIONS:")
    print("1. Ensure the Godot Editor is CLOSED before compiling and generating docs.")
    print("   (Having the editor open locks the GDExtension binary and prevents SCons from")
    print("   updating it, which causes doctool to miss your custom classes).")
    print("2. Ensure you have recently compiled your plugin (debug/release build) so that")
    print("   the test project's 'bin' folder contains the latest compiled binary.")
    print(f"\nTarget Godot Project Directory: {project_dir}")
    print(f"{'!' * 80}")

    if is_non_interactive():
        return  # CI / scripts / agents: the instructions above are the log
    choice = safe_input("\nPress Enter to continue, or type 'q' to cancel: ")
    if choice is None:
        print("\nCancelled (no input).")
        sys.exit(0)
    if choice.strip().lower() == "q":
        print("\nOperation cancelled by user.")
        sys.exit(0)


def print_documentation_guide() -> None:
    """Print formatting guidelines and BBCode attribute syntax directly to the user."""
    print(f"\n{'=' * 80}")
    print(f"{'GODOT XML DOCUMENTATION QUICK GUIDE':^80}")
    print(f"{'=' * 80}")
    print(f"Once generated, your XML files are located in: '{DOCS_SOURCE_DIR}'")
    print("You can style descriptions using BBCode-style tags inside the text fields:\n")

    print("1. CROSS-REFERENCING CLASSES & MEMBERS:")
    print("    • [Node2D]                    -> Links to another class reference.")
    print("    • [method Node.add_child]    -> Links to a specific method.")
    print("    • [member Node2D.position] -> Links to a class property.")
    print("    • [param spawn_pos]        -> Highlights a method parameter name.")
    print("    • [constant OK]            -> Links to an enum or constant value.\n")

    print("2. FORMATTING & CODE EXAMPLES:")
    print("    • [code]true[/code]         -> Inline monospaced code styling.")
    print("    • [codeblock]")
    print("      var factory = BulletFactory2D.new()")
    print("      factory.spawn()")
    print("      [/codeblock]              -> Multi-line code block display.")
    print("    • [b]bold text[/b]         -> Bold emphasis formatting.")
    print("    • [i]italic text[/i]       -> Italic emphasis formatting.")
    print(f"{'=' * 80}\n")


def validate_project_directory(project_dir: Path) -> bool:
    """Validate that the project directory contains a valid Godot project."""
    try:
        if not project_dir.is_dir() or not (project_dir / "project.godot").is_file():
            print(f"Error: The project directory at '{project_dir}' is not a valid Godot project.")
            print("Please check your configuration or run 'Select Godot Project Folder'.")
            return False
    except OSError as e:
        print(f"Error checking project dir: {e}")
        return False
    return True


def generate_docs(godot_exec: str, project_dir: Path) -> bool:
    """Run the Godot executable to generate documentation via --doctool."""
    if not validate_project_directory(project_dir):
        return False

    # Pre-validate exe exists (distinguishes bad exe from bad cwd).
    try:
        if not Path(godot_exec).exists():
            print(f"\nERROR: Godot executable not found at '{godot_exec}'. Check active path.")
            return False
    except OSError:
        pass

    print(f"\nUsing Godot executable: {godot_exec}")
    print(f"Project directory (CWD): {project_dir}")
    print(f"Documentation output directory: {PROJECT_ROOT}")

    try:
        cwd_resolved = str(project_dir.resolve())
        out_resolved = str(PROJECT_ROOT.resolve())
    except (OSError, RuntimeError):
        cwd_resolved = str(project_dir)
        out_resolved = str(PROJECT_ROOT)

    command = [
        str(godot_exec),
        "--headless",
        "--doctool",
        out_resolved,
        "--gdextension-docs",
    ]

    print(f"Running command: {quote_cmd(command)}")

    try:
        result = subprocess.run(
            command,
            cwd=cwd_resolved,
            capture_output=True,
            text=True,
            check=False,
            encoding="utf-8",
            errors="replace",
            timeout=120,
        )
    except FileNotFoundError:
        print(f"\nERROR: The executable '{godot_exec}' was not found. Please check your active path.")
        return False
    except subprocess.TimeoutExpired:
        print("\nERROR: Godot doctool timed out after 120s (hung?). Close editor/locks and retry.")
        return False
    except OSError as e:
        print(f"\nFile system error while running Godot: {e}\n")
        return False
    except Exception as e:  # noqa: BLE001 - Godot execution can fail in many ways, user is informed
        print(f"\nAn unexpected error occurred while running the executable: {e}\n")
        return False

    if result.returncode != 0:
        print("\nERROR: Failed to generate documentation. Godot exited with an error.")
        print(f"Error Details (stderr):\n{(result.stderr or '').strip()}")
        if (result.stdout or "").strip():
            print(f"Output (stdout):\n{(result.stdout or '').strip()}\n")
        return False

    print("\nDocumentation generated successfully.")
    if (result.stdout or "").strip():
        print(f"Godot Output (stdout):\n{(result.stdout or '').strip()}")
    # Verify XMLs actually landed (doctool outputs to PROJECT_ROOT/doc_classes).
    try:
        xmls = list(DOCS_SOURCE_DIR.glob("*.xml"))
        if not xmls:
            print(f"Warning: no XMLs found in {DOCS_SOURCE_DIR} after doctool run.")
    except OSError:
        pass
    return True


def main() -> None:
    """Main entry point for the script."""
    clear_screen()
    print_header()

    # Same lookup as the test tools: the configured path, else $GODOT_BIN
    # (CI, agents), else `godot` on PATH.
    import os as _os
    import shutil as _shutil

    godot_executable = config.getGodotActivePath() or _os.environ.get("GODOT_BIN", "") or (_shutil.which("godot") or "")
    project_dir = get_godot_project_dir()

    if not godot_executable:
        print("\n[!] ERROR: No active Godot Engine executable path found in configuration.", file=sys.stderr)
        print(  # noqa: E501
            "Please run option ('Select Godot Engine Executable Path') from the main setup menu first",
            file=sys.stderr,
        )
        print("to configure and select a valid Godot executable before generating documentation.", file=sys.stderr)
        _ = safe_input("\nPress Enter to exit...")
        sys.exit(1)

    display_warning()

    ok = generate_docs(godot_executable, project_dir)
    if ok:
        print(f"\nDone! Check the '{DOCS_SOURCE_DIR}' folder and customize your XML files.")
        print_documentation_guide()
        print(f"Official Documentation Reference: {GODOT_DOCS_URL}")
        print("\nAfter writing your custom documentation inside the files, remember to recompile your project!")
    else:
        print("\nDocumentation generation process failed.", file=sys.stderr)

    _ = safe_input("\nPress Enter to exit...")
    # Propagate doctool result so setup.py wizard and CI can branch on it.
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nOperation cancelled.")
        sys.exit(0)
