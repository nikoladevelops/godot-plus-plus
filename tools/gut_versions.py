"""The GUT release that runs on a Godot version, and installing it into test_project/addons/gut.

    python setup.py install-gut                 # the GUT for the Godot the tests use (GODOT_BIN / selected / godot)
    python setup.py install-gut --godot 4.5     # the GUT for another Godot version
    python setup.py install-gut --check         # exit 1 when the installed GUT cannot run on that Godot

GUT follows Godot: each release parses only on some Godot versions (a newer GUT uses
classes an older Godot lacks, an older GUT breaks on newer engines). Measured with this
template's suites and self-test (2026-12-08, Godot 4.5.2 / 4.6.3 / 4.7.2 / 4.8-rc3):
GUT 9.5.0 runs on 4.5 only, 9.6.1 on 4.6 to 4.8, 9.7.1 on 4.7 and 4.8. GUT before 9.5
has no error tracking, which the harness's exact error assertions need: the tests need
Godot 4.5 or newer (a plugin may still TARGET an older Godot; it is tested on 4.5+).
Add a row when a new Godot or GUT ships.
"""

from __future__ import annotations

import argparse
import io
import re
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.godot_versions import ROWS  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
PROJECT = ROOT / "test_project"
OLDEST_TESTED_GODOT = (4, 5)

# Godot major.minor -> the GUT release installed for it: the `gut` column of THE version
# table (tools/godot_versions.py).
GUT_FOR_GODOT: dict[str, str] = {row.godot: row.gut for row in ROWS}

# GUT release -> the Godot versions (major.minor) it was measured to run on.
GODOT_FOR_GUT: dict[str, tuple[str, ...]] = {
    "9.5.0": ("4.5",),
    "9.6.1": ("4.6", "4.7", "4.8"),
    "9.7.1": ("4.7", "4.8"),
}

# The git tag of each release (GUT's tags are not named alike: "9.3.1", "v9.5.0").
GUT_TAGS: dict[str, str] = {"9.5.0": "v9.5.0", "9.6.1": "v9.6.1", "9.7.1": "v9.7.1"}


def major_minor(version: str) -> tuple[int, int] | None:
    m = re.match(r"\s*v?(\d+)\.(\d+)", version or "")
    return (int(m.group(1)), int(m.group(2))) if m else None


def _key(mm: tuple[int, int]) -> str:
    return f"{mm[0]}.{mm[1]}"


def gut_for_godot(godot_version: str) -> str | None:
    """The GUT release for a Godot version; a Godot newer than the table takes the newest
    row; None for a Godot older than the harness supports (or an unreadable version)."""
    mm = major_minor(godot_version)
    if mm is None or mm < OLDEST_TESTED_GODOT:
        return None
    if _key(mm) in GUT_FOR_GODOT:
        return GUT_FOR_GODOT[_key(mm)]
    newest = max(GUT_FOR_GODOT, key=lambda v: tuple(int(x) for x in v.split(".")))
    if mm > tuple(int(x) for x in newest.split(".")):
        return GUT_FOR_GODOT[newest]
    return None


def gut_runs_on(gut_version: str, godot_version: str) -> bool:
    """True when that GUT is known to run on that Godot. A Godot newer than every measured
    one is assumed to run the newest GUT (the table gets a row once it is measured)."""
    mm = major_minor(godot_version)
    if mm is None or mm < OLDEST_TESTED_GODOT:
        return False
    if gut_version in GODOT_FOR_GUT and _key(mm) in GODOT_FOR_GUT[gut_version]:
        return True
    newest_godot = max((major_minor(k) or (0, 0)) for k in GUT_FOR_GODOT)
    return mm > newest_godot and gut_version == GUT_FOR_GODOT[_key(newest_godot)]


def installed_gut(project: Path = PROJECT) -> str | None:
    """The version in test_project/addons/gut/plugin.cfg, or None without GUT."""
    try:
        text = (project / "addons" / "gut" / "plugin.cfg").read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r'(?m)^\s*version\s*=\s*"([^"]+)"', text)
    return m.group(1) if m else None


def godot_version_of(godot: str) -> str | None:
    """`godot --version` (e.g. 4.7.2.stable.official...), None when it does not run."""
    try:
        out = subprocess.run(
            [godot, "--headless", "--version"], capture_output=True, text=True, errors="replace", timeout=60
        ).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    for line in reversed(out.strip().splitlines()):
        if major_minor(line):
            return line.strip()
    return None


def mismatch_message(godot_version: str, project: Path = PROJECT) -> str | None:
    """Why the installed GUT cannot run the tests on this Godot (with the fix), or None."""
    gut = installed_gut(project)
    mm = major_minor(godot_version)
    if mm is None:
        return None  # unknown Godot: let it run
    if mm < OLDEST_TESTED_GODOT:
        return (
            f"Godot {godot_version} is older than the test harness supports (Godot "
            f"{_key(OLDEST_TESTED_GODOT)} or newer: GUT before 9.5 cannot check errors). Your plugin may still "
            f"target it; run the tests with a newer Godot (GODOT_BIN=<path>, or setup.py > Select Godot Engine "
            "Executable Path)."
        )
    if gut is None or gut_runs_on(gut, godot_version):
        return None
    wanted = gut_for_godot(godot_version)
    return (
        f"GUT {gut} (test_project/addons/gut) does not run on Godot {godot_version}: install GUT {wanted}, the "
        f"release for Godot {_key(mm)}, with: python setup.py install-gut --godot {_key(mm)}"
    )


def retarget_note(target: str, project: Path = PROJECT) -> str | None:
    """What a new target Godot version means for the tests, or None when nothing changes."""
    mm = major_minor(target)
    if mm is None:
        return None
    if mm < OLDEST_TESTED_GODOT:
        return (
            f"Tests: the harness needs Godot {_key(OLDEST_TESTED_GODOT)} or newer. A plugin built for {_key(mm)} "
            f"loads in every newer Godot: test it there (CI tests from Godot {_key(OLDEST_TESTED_GODOT)} up)."
        )
    gut = installed_gut(project)
    if gut is None or gut_runs_on(gut, target):
        return None
    return (
        f"Tests: GUT {gut} does not run on Godot {_key(mm)}. To test with a Godot {_key(mm)} editor: "
        f"python setup.py install-gut --godot {_key(mm)} (CI installs the right GUT per Godot by itself)."
    )


def download_gut(version: str) -> bytes:
    tag = GUT_TAGS.get(version, f"v{version}")
    url = f"https://codeload.github.com/bitwes/Gut/zip/refs/tags/{tag}"
    with urllib.request.urlopen(url, timeout=120) as response:  # noqa: S310 - fixed https URL
        return response.read()


def install_gut(version: str, project: Path = PROJECT, archive: bytes | None = None) -> None:
    """Replace test_project/addons/gut with GUT `version` (its addons/gut folder only).
    The old folder stays in place until the new one is fully unpacked and checked."""
    data = archive if archive is not None else download_gut(version)
    target = project / "addons" / "gut"
    with tempfile.TemporaryDirectory(dir=project / "addons") as tmp:
        staged = Path(tmp) / "gut"
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            for name in z.namelist():
                parts = Path(name).parts
                if ".." in parts or Path(name).is_absolute():
                    raise ValueError(f"unsafe path in the GUT archive: {name}")
                if len(parts) > 3 and parts[1:3] == ("addons", "gut") and not name.endswith("/"):
                    dest = staged.joinpath(*parts[3:])
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    dest.write_bytes(z.read(name))
        cfg = staged / "plugin.cfg"
        m = re.search(r'(?m)^\s*version\s*=\s*"([^"]+)"', cfg.read_text(encoding="utf-8")) if cfg.is_file() else None
        got = m.group(1) if m else None
        if got != version:
            raise ValueError(f"the downloaded archive holds GUT {got!r}, not {version}")
        old = Path(tmp) / "old"
        if target.exists():
            target.rename(old)
        try:
            shutil.move(str(staged), str(target))
        except OSError:
            if old.exists() and not target.exists():
                old.rename(target)
            raise


def ensure_gut_for(godot_version: str, project: Path = PROJECT) -> int:
    """Install the GUT for that Godot unless the installed one already runs on it. 0 = ready."""
    mm = major_minor(godot_version)
    if mm is None:
        print(f"Unreadable Godot version {godot_version!r}.", file=sys.stderr)
        return 2
    if mm < OLDEST_TESTED_GODOT:
        mm = OLDEST_TESTED_GODOT
        print(f"The tests need Godot {_key(mm)} or newer: installing the GUT for Godot {_key(mm)}.")
    key = _key(mm)
    current = installed_gut(project)
    if current is not None and gut_runs_on(current, key):
        print(f"GUT {current} already runs on Godot {key}: nothing to do.")
        return 0
    wanted = gut_for_godot(key)
    if wanted is None:
        print(f"No GUT release is known for Godot {key}: add one to tools/gut_versions.py.", file=sys.stderr)
        return 1
    print(f"Installing GUT {wanted} (the release for Godot {key}) into test_project/addons/gut (was {current}).")
    try:
        install_gut(wanted, project)
    except (OSError, ValueError, zipfile.BadZipFile) as e:
        print(f"Could not install GUT {wanted}: {e}", file=sys.stderr)
        return 1
    print(f"GUT {wanted} installed. Commit test_project/addons/gut with your other changes.")
    return 0


def main(argv: list[str]) -> int:
    ap = argparse.ArgumentParser(description="Install the GUT release that runs on a Godot version.")
    ap.add_argument("--godot", help="Godot version (major.minor); default: the Godot the tests use")
    ap.add_argument("--check", action="store_true", help="only check; exit 1 when the installed GUT cannot run")
    args = ap.parse_args(argv)
    version = args.godot
    if not version:
        from run_tests import godot_binary

        version = godot_version_of(godot_binary())
        if version is None:
            print("Godot did not run: pass --godot <major.minor>.", file=sys.stderr)
            return 2
    if args.check:
        gut = installed_gut(PROJECT)
        if gut is None:
            print(
                f"No GUT in {PROJECT.name}/addons/gut: the tests cannot run. python setup.py install-gut installs "
                f"GUT {gut_for_godot(version) or '?'}, the release for Godot {version}."
            )
            return 1
        problem = mismatch_message(version, PROJECT)
        print(problem or f"GUT {gut} runs on Godot {version}.")
        return 1 if problem else 0
    return ensure_gut_for(version)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
