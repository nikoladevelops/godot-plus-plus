"""Switches LTO mode for release builds. Run: python tools/change_lto_mode.py"""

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
from tools.scons_helpers import clear_screen


def change_lto_setting() -> None:
    """Saves LTO mode (none/auto/thin/full) for release builds."""
    clear_screen()
    print("Configure Link Time Optimization (LTO) Tool by @realNikich")

    print(
        "Warning - This affects only the local release build, NOT the github actions workflow (for that check inside .github/workflows)"  # noqa: E501
    )
    print(
        "Warning - Enabling LTO optimization might cause issues on different platforms. If compilation fails all of a sudden disable it."  # noqa: E501
    )

    current_lto = config.getLtoMode()
    print(f"Current LTO Setting: {current_lto}\n")

    options = [
        ("none", "Disabled (Default - Recommended for compatibility & fast compilation)"),
        ("auto", "Auto (Enables best supported LTO method for target toolchain)"),
        ("thin", "Thin LTO (Clang/GCC thin Link Time Optimization)"),
        ("full", "Full LTO (Slower build/link time, max optimizations)"),
    ]

    print("Available options:")
    for idx, (mode, desc) in enumerate(options, start=1):
        marker = " (Current)" if mode == current_lto else ""
        print(f"  [{idx}] {mode.upper()} - {desc}{marker}")

    print("  [q] Quit without changing")

    while True:
        _u = safe_input("\nSelect an option (1-4) or 'q' to quit: ")
        if _u is None:
            print("\nCancelled (no input).")
            sys.exit(0)
        user_input = _u.strip().lower()

        if user_input == "q":
            print("Operation cancelled. Exiting...")
            sys.exit(0)

        if user_input.isdigit():
            choice_num = int(user_input)
            if 1 <= choice_num <= len(options):
                selected_mode = options[choice_num - 1][0]
                try:
                    config.setLtoMode(selected_mode)
                except ValueError as e:
                    print(f"\nError: {e}")
                    continue

                print(f"\nSuccessfully set LTO Mode to '{selected_mode}'!")
                if selected_mode == "thin":
                    print("Note: 'thin' requires Clang/LLVM or GCC; MSVC supports only none/auto/full.")
                _ = safe_input("\nPress Enter to continue...")
                return
            print(f"Invalid number! Enter 1-{len(options)}, or 'q'.")
            continue

        print(f"Invalid selection! Please enter a number between 1 and {len(options)}, or 'q'.")


if __name__ == "__main__":
    try:
        change_lto_setting()
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.")
        sys.exit(0)
