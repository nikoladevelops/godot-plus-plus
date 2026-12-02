#!/usr/bin/env python3
"""Puts the built libraries (bin/), the .gdextension manifest and the icons
into test_project/addons/<plugin>/ (SConstruct skips this on CI runners,
where CI is set), then writes the build stamp tools/run_tests.py checks."""

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.config_manager import config  # noqa: E402

plugin = config.getPluginName()
addon = ROOT / "test_project" / "addons" / plugin
(addon / "bin").mkdir(parents=True, exist_ok=True)
shutil.copytree(ROOT / "bin", addon / "bin", dirs_exist_ok=True)
shutil.copy2(ROOT / f"{plugin}.gdextension", addon / f"{plugin}.gdextension")
if (ROOT / "icons").is_dir():
    shutil.rmtree(addon / "icons", ignore_errors=True)
    shutil.copytree(ROOT / "icons", addon / "icons")
(addon / "bin" / ".build_stamp").write_text("ci\n", encoding="utf-8")
for path in sorted(addon.rglob("*")):
    print(path.relative_to(ROOT))
