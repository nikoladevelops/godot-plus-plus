"""Writes a new C++ class with everything it needs, or takes one away again.

    python setup.py new-class Weapon --base Resource    # src/weapon.hpp + .cpp, registered, with a test suite
    python setup.py new-class Turret --base Node2D      # a Node: its work runs from _notification
    python setup.py new-class Weapon --dry-run          # show what would be written
    python setup.py new-class Weapon --remove           # undo: delete what new-class wrote, unregister

What you get, following AGENTS.md §5 (every rule there is already applied):
  src/<name>.hpp / .cpp   GDCLASS, _bind_methods, one example property `speed`
                          whose setter refuses a negative value with one exact
                          error and keeps the old value, and (for Nodes) a
                          _notification instead of _ready/_process, which a game's
                          script would replace;
  register_types.cpp      the include and GDREGISTER_CLASS;
  test_project/tests/test_<name>.gd + its tests/README.md entry: defaults, round
                          trip, the refusal pinned to its exact text (and, for
                          Nodes, that it processes once in the tree).
Then: python setup.py build-debug && python setup.py test --suite test_<name>.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass
from pathlib import Path

# Bootstrap so absolute imports work whether run as `python tools/foo.py` or `python -m tools.foo`
if str(Path(__file__).resolve().parent.parent) not in sys.path:
    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from tools.api_lookup import Lookup, api_file, header_of, load_api, snake

ROOT = Path(__file__).resolve().parent.parent
REGISTER = Path("src") / "register_types.cpp"
TESTS_README = Path("test_project") / "tests" / "README.md"


@dataclass(frozen=True)
class NewClass:
    name: str
    base: str
    is_node: bool

    @property
    def file(self) -> str:
        return snake(self.name)

    @property
    def files(self) -> dict[Path, str]:
        return {
            Path("src") / f"{self.file}.hpp": self.header(),
            Path("src") / f"{self.file}.cpp": self.source(),
            Path("test_project") / "tests" / f"test_{self.file}.gd": self.test(),
        }

    @property
    def include_line(self) -> str:
        return f'#include "{self.file}.hpp"'

    @property
    def register_line(self) -> str:
        return f"\tGDREGISTER_CLASS({self.name})"

    @property
    def readme_line(self) -> str:
        what = "processes once in the tree" if self.is_node else "a plain Resource/Object"
        return (
            f"- `test_{self.file}.gd` — {self.name}: defaults, every property round trips, a negative speed is "
            f"refused with one exact error and keeps the old value ({what})."
        )

    def header(self) -> str:
        notification = (
            """	// Nodes do their work here, never in _ready/_process: a game's script
	// that defines _ready/_process REPLACES the C++ virtual of that name.
	void _notification(int p_what);
"""
            if self.is_node
            else ""
        )
        return f"""#pragma once

#include {header_of(self.base)}

using namespace godot;

class {self.name} : public {self.base} {{
	GDCLASS({self.name}, {self.base})

protected:
	static void _bind_methods();
{notification}
public:
	// Refuses a negative value with one error and keeps the old one.
	void set_speed(double p_speed);
	double get_speed() const;

private:
	double speed = 100.0;
}};
"""

    def source(self) -> str:
        notification = (
            f"""
void {self.name}::_notification(int p_what) {{
	switch (p_what) {{
		case NOTIFICATION_READY:
			set_process(true);
			break;
		case NOTIFICATION_PROCESS:
			// Per-frame work: get_process_delta_time() is the frame's delta.
			break;
		default:
			break;
	}}
}}
"""
            if self.is_node
            else ""
        )
        return f"""#include "{self.file}.hpp"

#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/core/math.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

void {self.name}::_bind_methods() {{
	ClassDB::bind_method(D_METHOD("set_speed", "speed"), &{self.name}::set_speed);
	ClassDB::bind_method(D_METHOD("get_speed"), &{self.name}::get_speed);
	// After both binds, or ClassDB drops the property. The hint never offers what the setter refuses.
	ADD_PROPERTY(PropertyInfo(Variant::FLOAT, "speed", PROPERTY_HINT_RANGE, "0,1000,0.1,or_greater"),
			"set_speed", "get_speed");
}}

void {self.name}::set_speed(double p_speed) {{
	if (!Math::is_finite(p_speed) || p_speed < 0.0) {{
		UtilityFunctions::push_error("{self.name}: speed must be a finite number >= 0, keeping the old value.");
		return;
	}}
	speed = p_speed;
}}

double {self.name}::get_speed() const {{
	return speed;
}}
{notification}"""

    def test(self) -> str:
        make = f"{self.name}.new()"
        node_test = (
            f"""

func test_it_processes_once_in_the_tree() -> void:
	var node: {self.name} = add({make})
	await idle(2)
	assert_true(node.is_processing(), "set_process(true) at NOTIFICATION_READY")
"""
            if self.is_node
            else ""
        )
        holder = "add(" if self.is_node else ""
        close = ")" if self.is_node else ""
        return f"""extends ExtensionTest
## {self.name}: defaults, every property round trips, a negative speed is
## refused with one exact error and keeps the old value.


func test_defaults() -> void:
	var it: {self.name} = {holder}{make}{close}
	assert_eq(it.speed, 100.0)


func test_every_property_round_trips() -> void:
	var it: {self.name} = {holder}{make}{close}
	var samples := {{TYPE_STRING: "text", TYPE_INT: 42, TYPE_FLOAT: 1.5, TYPE_BOOL: true}}
	var checked := 0
	for prop in ClassDB.class_get_property_list("{self.name}", true):
		if not (prop.usage & PROPERTY_USAGE_EDITOR) or not samples.has(prop.type):
			continue
		it.set(prop.name, samples[prop.type])
		assert_eq(it.get(prop.name), samples[prop.type], "%s round trips" % prop.name)
		checked += 1
	assert_gt(checked, 0, "at least one property was checked")


func test_negative_speed_is_refused_and_keeps_the_old_value() -> void:
	var it: {self.name} = {holder}{make}{close}
	it.speed = 5.0
	it.speed = -1.0
	expect_error_sequence(["{self.name}: speed must be a finite number >= 0, keeping the old value."])
	assert_eq(it.speed, 5.0, "old value kept")
	it.speed = NAN
	expect_error_sequence(["{self.name}: speed must be a finite number >= 0, keeping the old value."])
	assert_eq(it.speed, 5.0, "old value kept")
{node_test}"""


def check_request(name: str, base: str, root: Path, lookup: Lookup) -> str | None:
    """None when the class can be written, else why not."""
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", name):
        return f"'{name}' is not a PascalCase C++ class name (e.g. Weapon, EnemySpawner2D)."
    if name in lookup.classes or name in lookup.builtins:
        return f"'{name}' is already a Godot class: pick another name."
    if base not in lookup.classes:
        return f"Base '{base}' is not a Godot class. {lookup.describe(base).split('.', 1)[1].strip()}"
    if f"GDREGISTER_CLASS({name})" in (root / REGISTER).read_text(encoding="utf-8"):
        return f"{name} is already registered in {REGISTER}."
    existing = [str(p) for p in NewClass(name, base, False).files if (root / p).exists()]
    if existing:
        return f"These files exist already: {', '.join(existing)}."
    return None


def add_registration(text: str, cls: NewClass) -> str:
    # The block of the classes' #include "..." lines (not register_types.hpp's own line),
    # kept sorted the way clang-format sorts it.
    blocks = list(re.finditer(r'(?:^#include "[^"]+"\n)+', text, flags=re.M))
    classes = [b for b in blocks if any('"register_types.hpp"' not in line for line in b.group(0).splitlines())]
    block = (classes or blocks or [None])[0]
    if block is None:
        raise ValueError(f'{REGISTER}: no #include "..." line to add {cls.include_line} next to.')
    lines = sorted(block.group(0).splitlines() + [cls.include_line])
    text = text[: block.start()] + "\n".join(lines) + "\n" + text[block.end() :]
    # After the last class registration: never inside the load check's lines.
    registers = [
        m
        for m in re.finditer(r"^\s*GDREGISTER(?:_[A-Z_]+)?_CLASS\([^)]*\)\n", text, flags=re.M)
        if "PluginLoadCheck_" not in m.group(0)
    ]
    if not registers:
        raise ValueError(f"{REGISTER}: no GDREGISTER_CLASS line to add {cls.register_line.strip()} after.")
    at = registers[-1].end()
    return text[:at] + cls.register_line + "\n" + text[at:]


def remove_line(text: str, line: str) -> str:
    return text.replace(line + "\n", "", 1)


def create(cls: NewClass, root: Path) -> list[str]:
    """Writes the class, its registration and (with a test project) its suite. Everything is
    worked out first, so a registration that cannot be added leaves every file untouched."""
    done: list[str] = []
    register = root / REGISTER
    registered = add_registration(register.read_text(encoding="utf-8"), cls)
    tests_dir = root / TESTS_README.parent
    files = {rel: text for rel, text in cls.files.items() if rel.parts[0] != "test_project" or tests_dir.is_dir()}
    for rel, text in files.items():
        (root / rel).write_text(text, encoding="utf-8", newline="\n")
        done.append(f"wrote {rel.as_posix()}")
    register.write_text(registered, encoding="utf-8", newline="\n")
    done.append(f"registered {cls.name} in {REGISTER}")
    readme = root / TESTS_README
    if readme.is_file():
        readme.write_text(
            readme.read_text(encoding="utf-8").rstrip("\n") + "\n" + cls.readme_line + "\n",
            encoding="utf-8",
            newline="\n",
        )
        done.append(f"listed test_{cls.file}.gd in {TESTS_README.as_posix()}")
    elif not tests_dir.is_dir():
        missing = tests_dir.relative_to(root).as_posix()
        done.append(f"no test suite: {missing}/ does not exist (the test harness project)")
    return done


def remove(cls: NewClass, root: Path) -> list[str]:
    done: list[str] = []
    register = root / REGISTER
    text = register.read_text(encoding="utf-8")
    new = remove_line(remove_line(text, cls.include_line), cls.register_line)
    if new != text:
        register.write_text(new, encoding="utf-8", newline="\n")
        done.append(f"unregistered {cls.name}")
    for rel in cls.files:
        for path in (root / rel, root / rel.with_name(rel.name + ".uid")):
            if path.exists():
                path.unlink()
                done.append(f"deleted {path.relative_to(root).as_posix()}")
    for ext in (".os", ".o", ".obj"):  # the build's objects of the deleted source
        obj = root / "src" / f"{cls.file}{ext}"
        if obj.exists():
            obj.unlink()
            done.append(f"deleted src/{obj.name}")
    readme = root / TESTS_README
    if not readme.is_file():
        return done
    text = readme.read_text(encoding="utf-8")
    kept = "".join(line for line in text.splitlines(keepends=True) if not line.startswith(f"- `test_{cls.file}.gd`"))
    if kept != text:
        readme.write_text(kept, encoding="utf-8", newline="\n")
        done.append(f"removed test_{cls.file}.gd from {TESTS_README.as_posix()}")
    return done


def main(argv: list[str] | None = None, root: Path = ROOT) -> int:
    ap = argparse.ArgumentParser(prog="python setup.py new-class", description=(__doc__ or "").split("\n\n")[0])
    ap.add_argument("name", help="the C++ class name (PascalCase), e.g. Weapon")
    ap.add_argument("--base", default="Resource", help="the Godot class it extends (default: Resource)")
    ap.add_argument("--dry-run", action="store_true", help="print the files instead of writing them")
    ap.add_argument("--remove", action="store_true", help="undo new-class: delete its files and registration")
    args = ap.parse_args(sys.argv[1:] if argv is None else argv)
    from tools.config_manager import config

    lookup = Lookup(load_api(str(api_file(config.getGodotVersion(), root))))
    is_node = "Node" in lookup.chain(args.base)
    cls = NewClass(args.name, args.base, is_node)
    if args.remove:
        done = remove(cls, root)
        print("\n".join(done) if done else f"Nothing of {args.name} to remove.")
        if done:
            print("Rebuild (python setup.py build-debug): the library still contains the class until then.")
        return 0
    problem = check_request(args.name, args.base, root, lookup)
    if problem:
        print(problem)
        return 2
    if args.dry_run:
        for rel, text in cls.files.items():
            print(f"===== {rel.as_posix()}\n{text}")
        print(f"===== {REGISTER.as_posix()}: + {cls.include_line}, + {cls.register_line.strip()}")
        return 0
    print("\n".join(create(cls, root)))
    print(f"\nNext: python setup.py build-debug && python setup.py test --suite test_{cls.file}")
    print("Then document it: python setup.py docs. Undo: python setup.py new-class " + f"{cls.name} --remove")
    return 0


if __name__ == "__main__":
    sys.exit(main())
