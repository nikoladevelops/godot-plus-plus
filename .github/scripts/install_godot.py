#!/usr/bin/env python3
"""Downloads an official Godot editor build for this runner's OS and exports
GODOT_BIN for the next steps (tools/run_tests.py reads it).

    python .github/scripts/install_godot.py 4.7.2-stable
    python .github/scripts/install_godot.py 4.8-rc1

Any tag of github.com/godotengine/godot-builds works (stable, rc, beta, dev).
Linux and Windows: x86_64, or arm64 on an ARM runner. Windows gets the
*_console.exe (it prints to the pipes the runner reads).
macOS: the universal build up to 4.7; from 4.8 the editor ships per
architecture (macos.arm64 / macos.x86_64), so the runner's own is picked.
"""

import os
import platform
import stat
import sys
import tempfile
import urllib.error
import urllib.request
import zipfile
from pathlib import Path


def main() -> int:
    if len(sys.argv) != 2:
        print(__doc__)
        return 2
    version = sys.argv[1]
    system = platform.system()
    base = f"Godot_v{version}"
    arm = platform.machine().lower() in ("arm64", "aarch64")
    if system == "Linux":
        arch = "arm64" if arm else "x86_64"
        assets, binary = [f"{base}_linux.{arch}.zip"], f"{base}_linux.{arch}"
    elif system == "Windows" and arm:
        assets, binary = [f"{base}_windows_arm64.exe.zip"], f"{base}_windows_arm64_console.exe"
    elif system == "Windows":
        assets, binary = [f"{base}_win64.exe.zip"], f"{base}_win64_console.exe"
    elif system == "Darwin":
        arch = "arm64" if arm else "x86_64"
        assets, binary = [f"{base}_macos.universal.zip", f"{base}_macos.{arch}.zip"], "Godot.app/Contents/MacOS/Godot"
    else:
        print(f"unsupported runner OS: {system}")
        return 2
    target = Path(os.environ.get("RUNNER_TEMP", tempfile.gettempdir())) / "godot" / version
    target.mkdir(parents=True, exist_ok=True)
    archive = None
    for asset in assets:
        url = f"https://github.com/godotengine/godot-builds/releases/download/{version}/{asset}"
        print(f"downloading {url}")
        try:
            archive = target / asset
            urllib.request.urlretrieve(url, archive)
            break
        except urllib.error.HTTPError as e:
            print(f"  {e.code}: not in this release")
            archive = None
    if archive is None:
        print(f"no editor build of {version} for {system}")
        return 1
    with zipfile.ZipFile(archive) as z:
        z.extractall(target)
    exe = target / binary
    if not exe.exists():
        print(f"{binary} not found in {archive.name}: {sorted(p.name for p in target.iterdir())}")
        return 1
    exe.chmod(exe.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
    print(f"GODOT_BIN={exe}")
    env_file = os.environ.get("GITHUB_ENV")
    if env_file:
        with open(env_file, "a", encoding="utf-8") as f:
            f.write(f"GODOT_BIN={exe}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
