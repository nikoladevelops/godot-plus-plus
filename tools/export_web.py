"""Exports the test project for the web (with your extension) and serves it.

    python setup.py export-web              # debug export to test_project/export/web, then serve + open the browser
    python setup.py export-web --release    # release export (builds the release .wasm first if missing)
    python setup.py export-web --threads    # an export with Thread Support (SharedArrayBuffer)
    python setup.py export-web --no-serve   # export only

What it takes care of:
  - the web library: builds the matching .wasm (debug/release, threads or not)
    with `python setup.py build --platform web` when it is missing;
  - the export preset: adds a "Web (GDExtension)" preset to
    test_project/export_presets.cfg when the project has no Web preset, with
    GDExtension support ON (Godot's web exports load no extension without it);
  - the export templates: Godot's own web templates for your Godot version
    must be installed (Editor > Manage Export Templates), the tool says so.

Run: python tools/export_web.py --help
"""

from __future__ import annotations

import argparse
import re
import subprocess
import sys
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

from tools.config_manager import config
from tools.run_tests import godot_binary

ROOT = Path(__file__).resolve().parent.parent


def project() -> Path:
    """The configured Godot project folder (test_project/ by default)."""
    from tools.paths import get_godot_project_dir

    return get_godot_project_dir()


def export_dir() -> Path:
    return project() / "export" / "web"


PRESET_NAME = "Web (GDExtension)"


def shown(path: Path) -> str:
    """A path for messages: relative to the repository when inside it."""
    try:
        return path.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def web_library(release: bool, threads: bool) -> Path:
    """The .wasm the manifest names for this export flavor."""
    target = "template_release" if release else "template_debug"
    suffix = ".threads" if threads else ""
    name = config.getPluginName()
    return project() / "addons" / name / "bin" / "web" / f"lib{name}.web.{target}.wasm32{suffix}.single.wasm"


def find_web_preset(text: str) -> tuple[str, int, str] | None:
    """(name, index, options block) of the first Web preset in export_presets.cfg text."""
    for m in re.finditer(r"^\[preset\.(\d+)\]\s*$(.*?)(?=^\[preset\.\d+\]\s*$|\Z)", text, re.M | re.S):
        body = m.group(2)
        if re.search(r'^platform="Web"\s*$', body, re.M):
            name = re.search(r'^name="(.*)"\s*$', body, re.M)
            options = re.search(r"^\[preset\.%s\.options\]\s*$(.*?)(?=^\[|\Z)" % m.group(1), text, re.M | re.S)
            return (name.group(1) if name else "", int(m.group(1)), options.group(1) if options else "")
    return None


def preset_block(index: int, threads: bool) -> str:
    """A Web preset with every key Godot's editor reads (editor/export/editor_export.cpp,
    4.7: some are read without a default, and a missing one prints an error on
    every editor launch), set to Godot's own defaults; extensions support on."""
    return (
        f"\n[preset.{index}]\n\n"
        f'name="{PRESET_NAME}"\n'
        'platform="Web"\n'
        "runnable=true\n"
        "dedicated_server=false\n"
        'custom_features=""\n'
        'export_filter="all_resources"\n'
        'include_filter=""\n'
        'exclude_filter="export/*, tests/*, tests_meta/*, test_results/*"\n'
        'export_path="export/web/index.html"\n'
        "patches=PackedStringArray()\n"
        "patch_delta_encoding=false\n"
        "patch_delta_compression_level_zstd=19\n"
        "patch_delta_min_reduction=0.1\n"
        'patch_delta_include_filters="*"\n'
        'patch_delta_exclude_filters=""\n'
        'encryption_include_filters=""\n'
        'encryption_exclude_filters=""\n'
        "seed=0\n"
        "encrypt_pck=false\n"
        "encrypt_directory=false\n"
        "script_export_mode=2\n"
        f"\n[preset.{index}.options]\n\n"
        "variant/extensions_support=true\n"
        f"variant/thread_support={'true' if threads else 'false'}\n"
    )


def ensure_preset(threads: bool) -> str:
    """Name of the Web preset to export with; adds one when the project has none."""
    cfg = project() / "export_presets.cfg"
    text = cfg.read_text(encoding="utf-8") if cfg.exists() else ""
    found = find_web_preset(text)
    if found:
        name, _, options = found
        if not re.search(r"^variant/extensions_support=true\s*$", options, re.M):
            print(f'Warning: the Web preset "{name}" has GDExtension support OFF (Export > Web > Extensions Support):')
            print("the export will not load your extension.")
        return name
    indexes = [int(i) for i in re.findall(r"^\[preset\.(\d+)\]\s*$", text, re.M)]
    cfg.write_text(text + preset_block(max(indexes) + 1 if indexes else 0, threads), encoding="utf-8")
    print(f'Added the "{PRESET_NAME}" export preset to {shown(cfg)} (GDExtension support on).')
    return PRESET_NAME


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py export-web", description=(__doc__ or "").split("\n\n", 1)[0])
    ap.add_argument("--release", action="store_true", help="release export (default: debug)")
    ap.add_argument("--threads", action="store_true", help="export with Thread Support (needs the threads .wasm)")
    ap.add_argument("--no-serve", action="store_true", help="export only, do not start the local server")
    ap.add_argument("--port", type=int, default=8060)
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)

    from tools.paths import godot_project_problem

    problem = godot_project_problem(project())
    if problem:
        print(problem)
        return 2
    out_dir = export_dir()
    library = web_library(args.release, args.threads)
    if not library.exists():
        print(f"{library.name} is missing: building it now.")
        from tools.build import main as build_main

        build_args = ["--platform", "web", "--threads", "yes" if args.threads else "no"]
        if build_main(build_args + (["--release"] if args.release else [])) != 0:
            return 1

    preset = ensure_preset(args.threads)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir.parent / ".gdignore").touch()  # Godot must never import the exported files
    godot = godot_binary()
    mode = "--export-release" if args.release else "--export-debug"
    cmd = [godot, "--headless", "--path", str(project()), mode, preset, str(out_dir / "index.html")]
    print("Exporting:", " ".join(cmd))
    proc = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    output = proc.stdout + proc.stderr
    if "No export template found" in output or "export template" in output.lower() and proc.returncode != 0:
        print(output[-2000:])
        print("Install Godot's web export templates: python setup.py install-templates web")
        print("(or in the editor: Editor > Manage Export Templates > Download).")
        return 1
    if proc.returncode != 0 or not (out_dir / "index.html").exists():
        print(output[-3000:])
        print(f"Export failed (exit {proc.returncode}).")
        return 1
    print(f"Exported to {shown(out_dir)}.")
    if args.no_serve:
        return 0
    from tools.serve_web import main as serve_main

    return serve_main([str(out_dir), "--port", str(args.port)])


if __name__ == "__main__":
    sys.exit(main())
