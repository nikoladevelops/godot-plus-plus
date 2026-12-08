"""Updates this project's template files to the newest Godot++ version.

    python setup.py update-template                 # show the plan (changes nothing)
    python setup.py update-template --apply         # do it (backups in .template_backup/<time>/)
    python setup.py update-template --from ../godot-plus-plus   # a local template checkout instead of GitHub
    python setup.py update-template --apply --godot-cpp         # also move godot-cpp to the template's version
    python tools/update_template.py --project ../my-plugin      # from a template checkout:
                                                                # a project with no updater yet

Which files: tools/template_manifest.json (of the NEW template) lists the
files the template owns (tools, setup.py, SConstruct, CI, editor configs,
the test harness, AGENTS.md...). Your code, docs, icons, tests, config and
README are never touched.

How it stays safe: a file is replaced only when your copy is exactly a
version the template once shipped (checked against the template's own git
history), i.e. you never edited it. A file you edited is left alone and the
new version is written next to it as <file>.template-new for you to merge.
A file the template no longer ships is deleted only when you never edited it.
Nothing is committed: review with `git diff`, run `python setup.py check`.
"""

from __future__ import annotations

import argparse
import fnmatch
import json
import re
import shutil
import subprocess
import sys
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
if str(Path(__file__).resolve().parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent))

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = Path("tools") / "template_manifest.json"


@dataclass
class Plan:
    add: list[str] = field(default_factory=list)  # new in the template
    update: list[str] = field(default_factory=list)  # you never edited it: replaced
    conflict: list[str] = field(default_factory=list)  # you edited it: <file>.template-new
    remove: list[str] = field(default_factory=list)  # gone from the template, never edited: deleted
    keep_removed: list[str] = field(default_factory=list)  # gone from the template, but you edited it
    same: int = 0


def git(*args: str, cwd: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True, encoding="utf-8", errors="replace")


def owned_files(root: Path, manifest: dict[str, object]) -> set[str]:
    """Every file under `root` the manifest's globs own (posix paths, relative)."""
    patterns = [str(p) for p in manifest.get("owned", [])]  # type: ignore[union-attr]
    never = {str(p) for p in manifest.get("never", [])}  # type: ignore[union-attr]
    found: set[str] = set()
    for path in root.rglob("*"):
        if not path.is_file() or ".git" in path.parts:
            continue
        rel = path.relative_to(root).as_posix()
        if rel in never or rel.endswith(".template-new") or "__pycache__" in path.parts:
            continue
        if any(
            fnmatch.fnmatchcase(rel, pat.replace("/**", "/*")) or (pat.endswith("/**") and rel.startswith(pat[:-2]))
            for pat in patterns
        ):
            found.add(rel)
    return found


def blob_hash(template: Path, rel: str, file: Path) -> str | None:
    """The git blob id of `file` as the template repository would store `rel` (its eol rules applied)."""
    r = git("hash-object", f"--path={rel}", str(file), cwd=template)
    return r.stdout.strip() if r.returncode == 0 else None


def template_ever_shipped(template: Path, rel: str, file: Path) -> bool:
    """True when `file` is byte-for-byte a version of `rel` from the template's history."""
    blob = blob_hash(template, rel, file)
    if not blob:
        return False
    r = git("log", "--all", "--format=%H", f"--find-object={blob}", "--", rel, cwd=template)
    return r.returncode == 0 and bool(r.stdout.strip())


def same_content(a: Path, b: Path) -> bool:
    return a.read_bytes() == b.read_bytes()


def make_plan(project: Path, template: Path) -> Plan:
    manifest = json.loads((template / MANIFEST).read_text(encoding="utf-8"))
    old_manifest_path = project / MANIFEST
    old_manifest = json.loads(old_manifest_path.read_text(encoding="utf-8")) if old_manifest_path.exists() else manifest
    incoming = owned_files(template, manifest)
    local_owned = owned_files(project, old_manifest) | owned_files(project, manifest)
    plan = Plan()
    for rel in sorted(incoming):
        local = project / rel
        if not local.exists():
            plan.add.append(rel)
        elif same_content(local, template / rel):
            plan.same += 1
        elif template_ever_shipped(template, rel, local):
            plan.update.append(rel)
        else:
            plan.conflict.append(rel)
    for rel in sorted(local_owned - incoming):
        local = project / rel
        if template_ever_shipped(template, rel, local):
            plan.remove.append(rel)
        else:
            plan.keep_removed.append(rel)
    return plan


def manifest_notes(project: Path, template: Path) -> list[str]:
    """What the template's manifest has that the project's own (renamed) one lacks, and a
    plugin listed as its own dependency. The manifest is the user's: never written here."""
    from check_release_package import manifest_warnings

    mine = sorted(project.glob("*.gdextension"))
    theirs = template / "plugin_name.gdextension"
    if len(mine) != 1 or not theirs.is_file():
        return []

    def libraries(text: str) -> dict[str, str]:
        found: dict[str, str] = {}
        section = ""
        for line in text.splitlines():
            stripped = line.split(";", 1)[0].strip()
            if stripped.startswith("["):
                section = stripped
            elif section == "[libraries]" and (m := re.match(r'([\w.]+)\s*=\s*(".*")$', stripped)):
                found[m.group(1)] = m.group(2)
        return found

    own = libraries(mine[0].read_text(encoding="utf-8"))
    wanted = libraries(theirs.read_text(encoding="utf-8").replace("plugin_name", mine[0].stem))
    notes = [f"add to [libraries]: {key} = {value}" for key, value in wanted.items() if key not in own]
    return notes + manifest_warnings(mine[0])


def project_notes(project: Path, template: Path) -> list[str]:
    """Files of the user's that a newer template expects: the test project's license (it
    ships in the test project zip), a .gitignore that hides it (the zip takes tracked
    files only; templates before 2026-12 ignored every LICENSE under test_project/) or
    that does not ignore tools/config.local.json (this computer's Godot paths), and a
    src/register_types.cpp without the load check CI's runtime check calls."""
    notes: list[str] = []
    in_git = (project / ".git").exists()
    rel = "test_project/LICENSE"
    if (template / rel).is_file():
        if not (project / rel).is_file():
            notes.append(
                f"{rel} is missing: the test project zip ships without a license. Copy the template's "
                "(MIT) and put your name in it, or add the license you want"
            )
        elif in_git and git("check-ignore", "-q", rel, cwd=project).returncode == 0:
            notes.append(
                f".gitignore hides {rel}, so the test project zip leaves it out: replace the line "
                "test_project/**/LICENSE* with test_project/addons/**/LICENSE*"
            )
    register = project / "src" / "register_types.cpp"
    if register.is_file() and "PluginLoadCheck_" not in register.read_text(encoding="utf-8", errors="replace"):
        notes.append(
            "src/register_types.cpp has no load check: CI's runtime check and `python setup.py load-check` "
            "call it. Copy the PluginLoadCheck_<plugin> class and its registration from the template's "
            "src/register_types.cpp (rename plugin_name to your plugin's name)"
        )
    local = "tools/config.local.json"
    if in_git and git("check-ignore", "-q", local, cwd=project).returncode != 0:
        notes.append(
            f"add the line {local} to .gitignore: it holds this computer's Godot paths "
            "(they moved out of the committed tools/config.json)"
        )
    return notes


def print_plan(plan: Plan) -> None:
    def section(title: str, items: list[str]) -> None:
        if items:
            print(f"\n{title} ({len(items)}):")
            for rel in items:
                print(f"  {rel}")

    section("New template files (added)", plan.add)
    section("Updated (you never edited them)", plan.update)
    section("You edited these: the new version goes to <file>.template-new", plan.conflict)
    section("No longer in the template (deleted, you never edited them)", plan.remove)
    section("No longer in the template, but you edited them (kept)", plan.keep_removed)
    print(f"\nAlready current: {plan.same} file(s).")


def apply_plan(plan: Plan, project: Path, template: Path) -> Path:
    backup = project / ".template_backup" / time.strftime("%Y%m%d-%H%M%S")
    for rel in plan.update + plan.remove:
        dst = backup / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(project / rel, dst)
    for rel in plan.add + plan.update:
        dst = project / rel
        dst.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(template / rel, dst)
    for rel in plan.conflict:
        shutil.copy2(template / rel, project / (rel + ".template-new"))
    for rel in plan.remove:
        (project / rel).unlink()
    return backup


def fetch_template(source: str, branch: str, into: Path) -> Path:
    """A full clone (the history decides what you never edited)."""
    if Path(source).expanduser().is_dir():
        src = Path(source).expanduser().resolve()
        r = git("clone", "--quiet", "--no-local", str(src), str(into), cwd=into.parent)
        if r.returncode != 0:
            raise RuntimeError(f"could not clone {src}: {r.stderr.strip()}")
        # A local checkout may hold uncommitted changes: use its working tree.
        for rel in owned_files(src, json.loads((src / MANIFEST).read_text(encoding="utf-8"))) | {MANIFEST.as_posix()}:
            dst = into / rel
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src / rel, dst)
        return into
    r = git("clone", "--quiet", "--branch", branch, source, str(into), cwd=into.parent)
    if r.returncode != 0:
        raise RuntimeError(f"could not clone {source} ({branch}): {r.stderr.strip()}")
    return into


def godot_cpp_commit(repo: Path) -> str | None:
    """The godot-cpp commit a repository uses: its checked-out submodule when
    there is one (what it builds with), else the commit its history records."""
    checkout = repo / "godot-cpp"
    if (checkout / ".git").exists():
        head = git("rev-parse", "HEAD", cwd=checkout)
        if head.returncode == 0 and head.stdout.strip():
            return head.stdout.strip()
    r = git("ls-tree", "HEAD", "godot-cpp", cwd=repo)
    parts = r.stdout.split()
    return parts[2] if len(parts) >= 3 and parts[1] == "commit" else None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python setup.py update-template", description=(__doc__ or "").split("\n\n", 1)[0]
    )
    ap.add_argument("--apply", action="store_true", help="make the changes (default: only show the plan)")
    ap.add_argument("--from", dest="source", help="template repository URL or local checkout (default: the manifest's)")
    ap.add_argument("--branch", help="branch of the template repository (default: the manifest's)")
    ap.add_argument("--godot-cpp", action="store_true", help="also check out the template's godot-cpp version")
    ap.add_argument("--project", help="the project to update (default: the one this tool lives in)")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    project = Path(args.project).expanduser().resolve() if args.project else ROOT
    if not (project / "SConstruct").exists():
        print(f"{project} does not look like a Godot++ project (no SConstruct).")
        return 2
    if not shutil.which("git"):
        print("git is required: https://git-scm.com/downloads")
        return 2
    local_manifest = (
        json.loads((project / MANIFEST).read_text(encoding="utf-8")) if (project / MANIFEST).exists() else {}
    )
    if not args.source and not local_manifest and args.project:
        args.source = str(ROOT)  # an old project without a manifest: update from this template checkout
    source = args.source or str(
        local_manifest.get("repository", "https://github.com/nikoladevelops/godot-plus-plus.git")
    )
    branch = args.branch or str(local_manifest.get("branch", "main"))
    with tempfile.TemporaryDirectory(prefix="godotpp_template_") as tmp:
        try:
            template = fetch_template(source, branch, Path(tmp) / "template")
        except RuntimeError as e:
            print(e)
            return 1
        if not (template / MANIFEST).exists():
            print(f"{source} has no {MANIFEST}: it is not a Godot++ template, or a version from before the")
            print("updater existed. Update from a local checkout of the newest template instead:")
            print("    python setup.py update-template --from <path to the godot-plus-plus checkout>")
            return 1
        plan = make_plan(project, template)
        print(f"Template: {source} ({branch})")
        print_plan(plan)
        notes = manifest_notes(project, template)
        if notes:
            name = next(project.glob("*.gdextension")).name
            print(f"\nYour manifest {name} (yours: the updater never changes it, edit it by hand):")
            for note in notes:
                print(f"  {note}")
        notes = project_notes(project, template)
        if notes:
            print("\nYour files (edit them by hand):")
            for note in notes:
                print(f"  {note}")
        source_dir = Path(source).expanduser()
        theirs = godot_cpp_commit(source_dir if source_dir.is_dir() else template)
        ours = godot_cpp_commit(project)
        if theirs and ours and theirs != ours:
            print(
                f"\ngodot-cpp: the template uses {theirs[:10]}, you use {ours[:10]}"
                + (" (pass --godot-cpp to switch)." if not args.godot_cpp else ".")
            )
        if not args.apply:
            print("\nNothing changed. Run again with --apply to update.")
            return 0
        backup = apply_plan(plan, project, template)
        if args.godot_cpp and theirs and theirs != ours:
            git("fetch", "--quiet", "--tags", cwd=project / "godot-cpp")
            r = git("checkout", "--quiet", theirs, cwd=project / "godot-cpp")
            print("godot-cpp:", "switched." if r.returncode == 0 else f"could not switch: {r.stderr.strip()}")
    print(f"\nDone. Replaced files were backed up to {backup.relative_to(project)}.")
    if plan.conflict:
        print("Merge each <file>.template-new into your edited file, then delete it.")
    if "tools/update_template.py" in plan.update + plan.add:
        print("The updater itself was updated: run `python setup.py update-template` once more for what it now checks.")
    print("Review with `git diff`, then run: python setup.py check")
    return 0


if __name__ == "__main__":
    sys.exit(main())
