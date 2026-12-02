"""Checks whether a built Linux library runs on OTHER people's machines.

    python setup.py check-binary                 # every .so in bin/linux/
    python setup.py check-binary path/to/lib.so  # one library
    python setup.py check-binary --strict        # exit 1 when a library is not portable

A Linux library inherits two things from the machine that linked it:
  - the newest glibc (and libstdc++) symbol versions it calls: a game player
    with an older glibc cannot load it ("version `GLIBC_2.38' not found");
  - CPU instructions: godot-cpp links libstdc++ statically, and distributions
    built for newer CPUs ship a libstdc++.a full of them (CachyOS builds for
    x86-64-v3/v4: AVX2 / AVX-512). Measured on CachyOS: a plugin compiled
    with -march=x86-64 still carried 135 AVX-512 instructions from it, and
    crashes with "illegal instruction" on CPUs without AVX-512.

Portable Linux builds come from an old, generic distribution: the GitHub
release workflow (.github/workflows/build-plugin.yml, Ubuntu 22.04 = glibc
2.35, baseline x86-64), or a container of one. Build locally for yourself,
ship what CI built. Needs `readelf` (binutils) on Linux.
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# What "portable" means here: loads on Ubuntu 22.04 / Debian 12 era systems
# (glibc 2.35 / 2.36) and on every x86-64 CPU (baseline ISA).
MAX_GLIBC = (2, 35)
ISA_LEVELS = ("x86-64-baseline", "x86-64-v2", "x86-64-v3", "x86-64-v4")


@dataclass
class Report:
    path: Path
    glibc: tuple[int, ...] | None = None
    glibcxx: tuple[int, ...] | None = None
    isa_used: list[str] = field(default_factory=list)
    problems: list[str] = field(default_factory=list)

    @property
    def portable(self) -> bool:
        return not self.problems


def _version(text: str) -> tuple[int, ...]:
    return tuple(int(p) for p in text.split("."))


def newest_symbol_versions(readelf_versions: str) -> tuple[tuple[int, ...] | None, tuple[int, ...] | None]:
    """Newest GLIBC_x.y and GLIBCXX_x.y.z a library requires (readelf -V output)."""
    glibc = [_version(v) for v in re.findall(r"\bGLIBC_(\d+(?:\.\d+)+)\b", readelf_versions)]
    glibcxx = [_version(v) for v in re.findall(r"\bGLIBCXX_(\d+(?:\.\d+)+)\b", readelf_versions)]
    return (max(glibc) if glibc else None, max(glibcxx) if glibcxx else None)


def isa_levels(readelf_notes: str) -> list[str]:
    """The x86-64 ISA levels the library's GNU property note says it uses."""
    for line in readelf_notes.splitlines():
        if "x86 ISA used" in line or "x86 ISA needed" in line:
            return [level for level in ISA_LEVELS if level in line]
    return []


def analyze(path: Path, readelf: str) -> Report:
    report = Report(path)
    versions = subprocess.run([readelf, "-V", "-W", str(path)], capture_output=True, text=True).stdout
    notes = subprocess.run([readelf, "-n", "-W", str(path)], capture_output=True, text=True).stdout
    report.glibc, report.glibcxx = newest_symbol_versions(versions)
    report.isa_used = isa_levels(notes)
    if report.glibc and report.glibc > MAX_GLIBC:
        want = ".".join(map(str, MAX_GLIBC))
        report.problems.append(
            f"needs glibc {'.'.join(map(str, report.glibc))}: systems older than that (Ubuntu 22.04 has {want}) "
            "refuse to load it"
        )
    beyond = [level for level in report.isa_used if level in ("x86-64-v3", "x86-64-v4")]
    if beyond:
        report.problems.append(
            f"uses {', '.join(beyond)} instructions ({'AVX-512' if 'x86-64-v4' in beyond else 'AVX2'}): "
            "CPUs without them crash with 'illegal instruction'"
        )
    return report


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py check-binary", description=(__doc__ or "").split("\n\n", 1)[0])
    ap.add_argument("libraries", nargs="*", help="libraries to check (default: bin/linux/*.so)")
    ap.add_argument("--strict", action="store_true", help="exit 1 when a library is not portable")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    readelf = shutil.which("readelf")
    if not readelf:
        print("readelf (binutils) is not installed: nothing checked. Linux only; install binutils.")
        return 0
    paths = [Path(p) for p in args.libraries] or sorted((ROOT / "bin" / "linux").glob("*.so"))
    if not paths:
        print("No Linux library to check (build one first: python setup.py build-release).")
        return 0
    portable = True
    for path in paths:
        r = analyze(path, readelf)
        glibc = ".".join(map(str, r.glibc)) if r.glibc else "-"
        print(f"{path.name}: glibc {glibc}, ISA {', '.join(r.isa_used) or 'not recorded'}")
        for problem in r.problems:
            print(f"  NOT PORTABLE: {problem}")
        portable = portable and r.portable
    if not portable:
        print(
            "\nShip Linux libraries built by the GitHub release workflow (Ubuntu 22.04) or in a container of an old,"
            "\ngeneric distribution; this machine's build is fine for your own testing."
        )
    return 1 if (args.strict and not portable) else 0


if __name__ == "__main__":
    sys.exit(main())
