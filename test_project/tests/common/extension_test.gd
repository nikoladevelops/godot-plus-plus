class_name ExtensionTest
extends GutTest
## Base class for every test file of this extension (tools/run_tests.py runs
## each file in its own headless Godot process).
##
## The contract every test gets for free:
##   - STRICT errors: any push_error / engine error the test did not claim
##     with an expect_* helper fails it (GUT strict mode).
##   - after each test: zero new orphan nodes, and no push_warning left
##     unclaimed (warnings are API like errors: pin each with
##     expect_warning_sequence).
##   - the runner adds: no leaked Object / RID / resource / StringName at exit
##     (Godot's --verbose exit report), no SCRIPT ERROR.
##
## Waiting rules:
##   - idle(n) resumes on an idle (process) frame after exactly n frames.
##   - physics(n) resumes INSIDE the n-th physics frame (before nodes that
##     process later in that frame ran).
##   - never GUT's wait_*_frames: they resume after n+1 frames and skew every
##     frame-counted assert (tools/lint_tests.py rejects them).


func after_each() -> void:
	await idle()
	assert_no_new_orphans("test left orphan nodes behind")
	# GUT closes the test's error list before after_each: read every list,
	# marking what is reported so each warning is reported once.
	var unclaimed: Array[String] = []
	var lists: Dictionary = gut.error_tracker.errors.items
	for key in lists:
		for err in lists[key]:
			if not err.handled and _is_tracked_warning(err):
				err.handled = true
				unclaimed.append(str(err.code))
	assert_eq(unclaimed.size(), 0, "unclaimed warnings (pin them with expect_warning_sequence): %s" % str(unclaimed))


## True for a tracked push_warning. GUT 9.5 (the release for Godot 4.5) has no
## is_push_warning(); every release names the reporting function.
func _is_tracked_warning(err: Object) -> bool:
	return err.get("function") == &"push_warning"


## Resume on an idle frame after exactly `frames` frames.
func idle(frames: int = 2) -> void:
	for i in frames:
		await get_tree().process_frame


## Resume inside the physics frame after exactly `frames` physics ticks.
func physics(frames: int = 1) -> void:
	for i in frames:
		await get_tree().physics_frame


## Adds a node under the test; it is freed automatically after the test.
func add(node: Node) -> Node:
	return add_child_autofree(node)


## The PRECISE form (prefer it): the unclaimed errors since the last expect_*
## call are exactly `texts.size()` errors, in order, each containing its entry
## (case-insensitive). Extra, missing or reordered errors fail with the list.
## Call it RIGHT AFTER the call that should fail.
func expect_error_sequence(texts: Array, msg := "") -> void:
	var seen: Array[String] = []
	var errs: Array = []
	for err in get_errors():
		if not err.handled and (err.is_push_error() or err.is_engine_error()):
			err.handled = true
			errs.append(err)
			seen.append(str(err.code))
	var ok: bool = errs.size() == texts.size()
	if ok:
		for i in texts.size():
			if not errs[i].contains_text(str(texts[i])):
				ok = false
				break
	assert_true(ok, "%sexpected errors %s, got %s" % [(msg + ": ") if msg != "" else "", str(texts), str(seen)])


## Same contract for push_warning (expect_error_sequence ignores warnings).
## expect_warning_sequence([]) pins that a call stays silent.
func expect_warning_sequence(texts: Array, msg := "") -> void:
	var seen: Array[String] = []
	var warns: Array = []
	for err in get_errors():
		if not err.handled and _is_tracked_warning(err):
			err.handled = true
			warns.append(err)
			seen.append(str(err.code))
	var ok: bool = warns.size() == texts.size()
	if ok:
		for i in texts.size():
			if not warns[i].contains_text(str(texts[i])):
				ok = false
				break
	assert_true(ok, "%sexpected warnings %s, got %s" % [(msg + ": ") if msg != "" else "", str(texts), str(seen)])


## One expected error containing `text` (exactly one).
func expect_error(text: String, msg := "") -> void:
	expect_error_sequence([text], msg)


## EXACTLY `count` unclaimed errors/warnings containing `text` (for loops
## that report once per element).
func expect_errors_containing(text: String, count := 1, msg := "") -> int:
	var seen := 0
	for err in get_errors():
		if not err.handled and err.contains_text(text):
			err.handled = true
			seen += 1
	assert_eq(seen, count, (msg + ": " if msg != "" else "") + "errors containing '%s'" % text)
	return seen


## A mid-test checkpoint: no unclaimed error since the last expect_* call
## (warnings are not errors: pin silence with expect_warning_sequence([])).
func expect_no_errors(msg := "") -> void:
	expect_error_sequence([], msg if msg != "" else "no errors expected here")


## A wall-clock budget in ms, scaled by GODOTPP_TIME_BUDGET_SCALE (default 1):
## sanitizer runs (tools/run_sanitizer_tests.py) execute several times slower.
func time_budget_ms(ms: float) -> float:
	var scale := OS.get_environment("GODOTPP_TIME_BUDGET_SCALE")
	return ms * (float(scale) if scale.is_valid_float() else 1.0)
