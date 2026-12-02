# Tests

Every file under `tests/` is a GUT suite extending `ExtensionTest`
(`tests/common/extension_test.gd`). `python setup.py test` (or
`python tools/run_tests.py`) runs each file in its own headless Godot process
and fails it on a failed assert, an unclaimed error or warning, a new orphan
node, a leak in Godot's exit report or a script error. `tests_meta/` holds the
canaries `python setup.py self-test` uses to prove the harness still catches
all of that; they never run in the normal suite.

Every suite is listed here (the test lint fails otherwise), with the contract
it pins:

- `test_item_data.gd` — ItemData: defaults, every property round trips (ClassDB sweep), a negative price is refused with one exact error and keeps the old value, the price hint never offers what the setter refuses, object arguments are read by id (a freed node is refused, never dereferenced; arrays skip freed nodes), the 10k-number helper stays in range and warns once on an inverted range.
