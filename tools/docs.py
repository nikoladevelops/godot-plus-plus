"""The class reference workflow in one command.

    python setup.py docs            # build, regenerate doc_classes/, list what is undocumented,
                                    # rebuild (the docs compile into the library), verify in an editor
    python setup.py docs --check    # only report undocumented members (exit 1 if any): for CI

Steps:
  1. build the debug library (new bound methods must exist for the doctool);
  2. regenerate doc_classes/*.xml (Godot's --doctool keeps every description
     you wrote, adds new members empty, drops removed ones);
  3. list every class, method, member, signal and constant without a
     description (write them in the XML, BBCode: [method X.y], [member X.z]);
  4. rebuild: the docs are compiled INTO the library;
  5. open a headless editor and check every documented class shows its
     description in Help (tests/editor_smoke/class_reference_smoke.tscn).

An editor that is already open keeps the class reference it loaded (Godot
does not refresh it on a docs-only rebuild, even with hot reload): use
Project > Reload Current Project to see the new text.
"""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "doc_classes"

# Elements whose own <description> must be written (section, child element, kind).
_SECTIONS = (
    ("methods", "method", "method"),
    ("members", "member", "member"),
    ("signals", "signal", "signal"),
    ("constants", "constant", "constant"),
)


def undocumented(xml_text: str) -> list[str]:
    """'Class', 'Class.method()', 'Class.member', ... that have no description text."""
    root = ET.fromstring(xml_text)
    cls = root.get("name", "?")
    missing: list[str] = []
    brief = (root.findtext("brief_description") or "").strip()
    if not brief:
        missing.append(f"{cls} (brief_description)")
    for section, tag, kind in _SECTIONS:
        for el in root.findall(f"{section}/{tag}"):
            # members and constants keep their text directly; methods and signals in <description>.
            text = el.findtext("description") if kind in ("method", "signal") else el.text
            if not (text or "").strip():
                suffix = "()" if kind == "method" else ""
                missing.append(f"{cls}.{el.get('name')}{suffix} ({kind})")
    return missing


def report_undocumented() -> list[str]:
    missing: list[str] = []
    for path in sorted(DOCS.glob("*.xml")):
        missing += undocumented(path.read_text(encoding="utf-8"))
    return missing


def run(script: str, *args: str) -> int:
    env = dict(os.environ, GODOTPP_NONINTERACTIVE="1")
    return subprocess.run([sys.executable, str(ROOT / "tools" / script), *args], cwd=ROOT, env=env).returncode


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py docs", description=(__doc__ or "").split("\n\n", 1)[0])
    ap.add_argument("--check", action="store_true", help="only list undocumented members; exit 1 when there are any")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    if not args.check:
        for step, (script, script_args) in enumerate(
            (("compile_debug_build.py", ()), ("generate_xml_docs.py", ())), start=1
        ):
            print(f"\n[{step}/5] {script}")
            if run(script, *script_args) != 0:
                print(f"docs: stopped at {script}.")
                return 1
    missing = report_undocumented()
    print(f"\n{'' if args.check else '[3/5] '}Undocumented: {len(missing)}")
    for item in missing:
        print("  " + item)
    if args.check:
        return 1 if missing else 0
    print("\n[4/5] Rebuilding (the docs compile into the library)")
    if run("compile_debug_build.py") != 0:
        return 1
    print("\n[5/5] Checking the class reference in a headless editor")
    rc = run("run_editor_smoke.py", "--scene", "class_reference_smoke")
    print("\nDone." if rc == 0 else "\nThe editor does not show every description (see above).")
    print("An editor that is open now: Project > Reload Current Project to load the new class reference.")
    if missing:
        print(f"Write the {len(missing)} missing description(s) in doc_classes/, then run python setup.py docs again.")
    return rc


if __name__ == "__main__":
    sys.exit(main())
