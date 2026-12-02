"""Prints tutorial links. Run: python tools/tutorials.py"""

from __future__ import annotations

import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))


def main() -> None:
    """Prints video + repo + support links."""
    print("Find Godot C++ GDExtension Tutorials Here: https://youtube.com/@realNikich\n")
    print("Official GitHub Repository: https://github.com/nikoladevelops/godot-plus-plus\n")

    print("The whole point of this template is to make it easy for anyone to write C++ performant code for Godot.\n")
    print("If you enjoy my work you can support me on Ko-fi or Patreon.")
    print("https://ko-fi.com/realnikich")
    print("https://patreon.com/realnikich")
    try:
        from tools.file_utils import safe_input as _safe

        _ = _safe("Press any key to continue...")
    except (OSError, RuntimeError, KeyboardInterrupt):
        pass


if __name__ == "__main__":
    main()
