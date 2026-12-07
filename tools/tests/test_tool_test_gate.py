"""tools/tests/run_tool_tests.py: the tool tests run in the template (and forks), never in a user's plugin."""

from __future__ import annotations

import contextlib
import io
import os
import unittest
from unittest import mock

from tools.tests import run_tool_tests as gate


class GateTest(unittest.TestCase):
    def decide(self, name: str, url: str) -> bool:
        with (
            mock.patch.object(gate, "plugin_name", return_value=name),
            mock.patch.object(gate, "origin_url", return_value=url),
        ):
            return gate.is_template_repository()

    def test_the_template_and_its_forks_run_them(self) -> None:
        self.assertTrue(self.decide("plugin_name", "https://github.com/nikoladevelops/godot-plus-plus.git"))
        self.assertTrue(self.decide("plugin_name", "https://github.com/someone/godot-plus-plus"))
        self.assertTrue(self.decide("plugin_name", "git@github.com:someone/godot-plus-plus.git"))

    def test_a_users_plugin_skips_them(self) -> None:
        self.assertFalse(self.decide("laser_tag", "https://github.com/nikoladevelops/godot-plus-plus.git"))
        self.assertFalse(self.decide("plugin_name", "https://github.com/someone/my-plugin.git"))
        self.assertFalse(self.decide("plugin_name", ""))  # a zip download: no git
        self.assertFalse(self.decide("plugin_name", "https://github.com/someone/godot-plus-plus-fun"))

    def test_a_skip_is_green_and_says_how_to_run_them(self) -> None:
        out = io.StringIO()
        with (
            mock.patch.object(gate, "is_template_repository", return_value=False),
            mock.patch.dict(os.environ, {"GODOTPP_TOOL_TESTS": ""}),
            contextlib.redirect_stdout(out),
        ):
            self.assertEqual(gate.main(), 0)
        self.assertIn("GODOTPP_TOOL_TESTS=1", out.getvalue())


if __name__ == "__main__":
    unittest.main()
