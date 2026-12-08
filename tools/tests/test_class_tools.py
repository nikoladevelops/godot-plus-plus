"""python setup.py api (the real Godot API, typed like godot-cpp) and
python setup.py new-class (write, register and test a class; --remove undoes it)."""

from __future__ import annotations

import re
import shutil
import tempfile
import unittest
from pathlib import Path

from tools import api_lookup, new_class
from tools.tests.helpers import ROOT

API = api_lookup.Lookup(api_lookup.load_api(str(api_lookup.api_file("4.7"))))
GEN = ROOT / "godot-cpp" / "gen" / "include" / "godot_cpp" / "classes"


class ApiLookupTest(unittest.TestCase):
    def test_types_follow_godot_cpp(self) -> None:
        self.assertEqual(API.cpp_type("float"), "double")
        self.assertEqual(API.cpp_type("int"), "int64_t")
        self.assertEqual(API.cpp_type("int", "int32"), "int32_t")
        self.assertEqual(API.cpp_type("Texture2D"), "Ref<Texture2D>", "RefCounted classes live in Ref<>")
        self.assertEqual(API.cpp_type("Node"), "Node *")
        self.assertEqual(API.cpp_type("typedarray::Node"), "TypedArray<Node>")
        self.assertEqual(API.cpp_type("typedarray::Texture2D"), "TypedArray<Ref<Texture2D>>")
        self.assertEqual(API.cpp_type("enum::Node.ProcessMode"), "Node::ProcessMode")
        self.assertEqual(API.cpp_type("bitfield::Control.SizeFlags"), "BitField<Control::SizeFlags>")
        self.assertEqual(API.cpp_type("enum::Error"), "Error")

    def test_headers_follow_godot_cpp_names(self) -> None:
        self.assertEqual(api_lookup.header_of("Node2D"), "<godot_cpp/classes/node2d.hpp>")
        self.assertEqual(api_lookup.header_of("AnimatedSprite2D"), "<godot_cpp/classes/animated_sprite2d.hpp>")
        self.assertEqual(api_lookup.header_of("HTTPRequest"), "<godot_cpp/classes/http_request.hpp>")
        self.assertEqual(api_lookup.header_of("ClassDB"), "<godot_cpp/classes/class_db_singleton.hpp>")

    @unittest.skipUnless(GEN.is_dir(), "needs a built godot-cpp (gen/ headers)")
    def test_every_class_header_exists_and_return_types_match_the_generated_headers(self) -> None:
        missing = [c for c in API.classes if not (GEN / api_lookup.header_of(c)[19:-1]).is_file()]
        self.assertEqual(missing, [])
        wrong: list[str] = []
        for name in ("Node", "Node2D", "Sprite2D", "AnimatedSprite2D", "Area2D", "Engine", "ResourceLoader", "Timer"):
            text = re.sub(r"\s+", " ", (GEN / api_lookup.header_of(name)[19:-1]).read_text(encoding="utf-8"))
            for m in API.classes[name].get("methods", []):
                if m.get("is_virtual") or (name, m["name"]) == ("Node", "get_node"):
                    continue
                line = API.method_line(m, owner=name).strip()
                ret = line.split(" " + m["name"] + "(")[0].replace("static ", "").replace("template <typename T> ", "")
                pattern = re.escape(ret).replace(r"\ \*", r"\s*\*") + r"\s*" + re.escape(m["name"]) + r"\("
                if not re.search(pattern, text):
                    wrong.append(f"{name}.{m['name']}: {ret}")
        self.assertEqual(wrong, [])
        node = (GEN / "node.hpp").read_text(encoding="utf-8")
        self.assertIn("T *get_node(const NodePath &p_path) const", node, "the template form the lookup shows")

    def test_describe_filter_inherited_and_unknown(self) -> None:
        text = API.describe("Node2D", "global_position")
        self.assertIn("void set_global_position(Vector2 position)", text)
        self.assertIn("Vector2 get_global_position() const", text)
        self.assertNotIn("rotation", text)
        self.assertIn("get_global_mouse_position", API.describe("Node2D", "mouse", inherited=True))
        self.assertIn("Did you mean: AnimatedSprite2D", API.describe("Sprit"))
        self.assertIn("Vector2 normalized() const", API.describe("Vector2", "normalized"))
        self.assertIn("singleton: Engine::get_singleton()", API.describe("Engine"))
        self.assertIn("RefCounted: hold it in Ref<>", API.describe("Texture2D"))
        self.assertIn("get_node<Sprite2D>", API.describe("Node", "get_node"), "godot-cpp's template form")

    def test_search_covers_classes_members_and_utilities(self) -> None:
        hits = API.search("push_error").splitlines()
        self.assertIn("utility UtilityFunctions::push_error", hits)
        self.assertIn("method CanvasItem.get_global_mouse_position", API.search("get_global_mouse").splitlines())
        self.assertIn("Nothing", API.search("zzzz_no_such_name"))

    def test_the_command_reads_the_configured_version(self) -> None:
        self.assertEqual(api_lookup.main(["Node2D", "--filter", "skew", "--version", "4.7"]), 0)
        self.assertEqual(api_lookup.main(["NoSuchClass", "--version", "4.7"]), 1)
        self.assertEqual(api_lookup.main([]), 2)


class NewClassTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp())
        (self.tmp / "src").mkdir()
        shutil.copy2(ROOT / "src" / "register_types.cpp", self.tmp / "src")
        (self.tmp / "test_project" / "tests").mkdir(parents=True)
        shutil.copy2(ROOT / "test_project" / "tests" / "README.md", self.tmp / "test_project" / "tests")
        (self.tmp / "godot-cpp" / "gdextension").mkdir(parents=True)
        shutil.copy2(api_lookup.api_file("4.7"), self.tmp / "godot-cpp" / "gdextension")
        self.before = {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, *args: str) -> int:
        from unittest import mock

        with mock.patch("builtins.print"):
            return new_class.main(list(args), root=self.tmp)

    def test_without_a_test_project_the_class_is_made_without_a_suite(self) -> None:
        shutil.rmtree(self.tmp / "test_project")
        self.assertEqual(self.run_tool("Weapon", "--base", "Resource"), 0)
        self.assertTrue((self.tmp / "src" / "weapon.hpp").is_file())
        self.assertIn("GDREGISTER_CLASS(Weapon)", (self.tmp / "src" / "register_types.cpp").read_text(encoding="utf-8"))
        self.assertFalse((self.tmp / "test_project").exists(), "no test project is invented")

    def test_a_failed_registration_changes_nothing(self) -> None:
        (self.tmp / "src" / "register_types.cpp").write_text("// no includes, no registrations\n", encoding="utf-8")
        self.before = {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}
        with self.assertRaises(ValueError):
            self.run_tool("Weapon", "--base", "Resource")
        after = {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}
        self.assertEqual(after, self.before, "nothing written when the registration cannot be added")

    def test_a_resource_class_is_written_registered_and_listed(self) -> None:
        self.assertEqual(self.run_tool("Weapon", "--base", "Resource"), 0)
        reg = (self.tmp / "src" / "register_types.cpp").read_text(encoding="utf-8")
        self.assertIn('#include "weapon.hpp"', reg)
        self.assertIn("\tGDREGISTER_CLASS(ItemData)\n\tGDREGISTER_CLASS(Weapon)\n", reg, "after the classes")
        self.assertLess(reg.index("GDREGISTER_CLASS(Weapon)"), reg.index("GDREGISTER_INTERNAL_CLASS(PluginLoadCheck_"))
        includes = re.findall(r'^#include "[^"]+"', reg, flags=re.M)
        self.assertEqual(includes[0], '#include "register_types.hpp"', "its own header first (clang-format)")
        self.assertEqual(includes[1:], sorted(includes[1:]), "clang-format's order for the class includes")
        header = (self.tmp / "src" / "weapon.hpp").read_text(encoding="utf-8")
        self.assertIn("#include <godot_cpp/classes/resource.hpp>", header)
        self.assertIn("GDCLASS(Weapon, Resource)", header)
        self.assertNotIn("_notification", header, "only Nodes get one")
        test = (self.tmp / "test_project" / "tests" / "test_weapon.gd").read_text(encoding="utf-8")
        self.assertTrue(test.startswith("extends ExtensionTest"))
        self.assertIn('"Weapon: speed must be a finite number >= 0, keeping the old value."', test)
        self.assertIn(
            "- `test_weapon.gd` — Weapon:", (self.tmp / "test_project/tests/README.md").read_text(encoding="utf-8")
        )

    def test_a_node_works_from_notification_and_its_test_adds_it_to_the_tree(self) -> None:
        self.assertEqual(self.run_tool("Turret", "--base", "Node2D"), 0)
        self.assertIn("void _notification(int p_what);", (self.tmp / "src" / "turret.hpp").read_text(encoding="utf-8"))
        self.assertIn("case NOTIFICATION_READY:", (self.tmp / "src" / "turret.cpp").read_text(encoding="utf-8"))
        test = (self.tmp / "test_project" / "tests" / "test_turret.gd").read_text(encoding="utf-8")
        self.assertIn("var it: Turret = add(Turret.new())", test, "a Node in a test is added (no orphan)")
        self.assertIn("func test_it_processes_once_in_the_tree", test)

    def test_remove_restores_every_file_exactly(self) -> None:
        self.run_tool("Weapon", "--base", "Resource")
        self.run_tool("Turret", "--base", "Node2D")
        (self.tmp / "src" / "weapon.os").write_text("object", encoding="utf-8")
        (self.tmp / "test_project" / "tests" / "test_weapon.gd.uid").write_text("uid://x", encoding="utf-8")
        self.assertEqual(self.run_tool("Turret", "--remove"), 0)
        self.assertEqual(self.run_tool("Weapon", "--remove"), 0)
        after = {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}
        self.assertEqual(after, self.before)
        self.assertEqual(self.run_tool("Weapon", "--remove"), 0, "removing twice is harmless")

    def test_bad_requests_change_nothing(self) -> None:
        for args in (("weapon",), ("Node",), ("Vector2",), ("Gun", "--base", "Sprit"), ("Gun", "--base", "Vector2")):
            self.assertEqual(self.run_tool(*args), 2, args)
        self.run_tool("Weapon")
        snapshot = {p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}
        self.assertEqual(self.run_tool("Weapon"), 2, "twice: refused")
        self.assertEqual({p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}, snapshot)

    def test_dry_run_writes_nothing(self) -> None:
        self.assertEqual(self.run_tool("Weapon", "--dry-run"), 0)
        self.assertEqual({p: p.read_bytes() for p in self.tmp.rglob("*") if p.is_file()}, self.before)


if __name__ == "__main__":
    unittest.main()
