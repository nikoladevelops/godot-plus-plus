@tool
extends Node
## Editor smoke probe (tools/run_editor_smoke.py): runs INSIDE the headless
## editor. An ItemData edited and saved in the editor (ResourceSaver, the
## path the inspector uses) loads back with every property, and its price
## hint is the range the setter accepts. Prints one "SMOKE OK" line, or
## "SMOKE FAIL: <step>" lines, then quits the editor.
##
## INERT unless the editor was started by the smoke runner (user argument
## --godotpp-editor-smoke): a developer opening this scene is never touched.
## Copy this file and its scene for your own editor-only code.

const RUNNER_FLAG := "--godotpp-editor-smoke"

var frame := 0
var failures: Array = []


func _process(_delta: float) -> void:
	if not Engine.is_editor_hint() or not OS.get_cmdline_user_args().has(RUNNER_FLAG):
		set_process(false)
		return
	frame += 1
	if frame != 5:
		return
	var item := ItemData.new()
	item.item_name = "Editor Sword"
	item.description = "Saved by the smoke probe."
	item.price = 7
	var path := "user://smoke_item_data.tres"
	if ResourceSaver.save(item, path) != OK:
		_fail("ResourceSaver.save failed")
	else:
		var loaded := ResourceLoader.load(path, "", ResourceLoader.CACHE_MODE_IGNORE) as ItemData
		if loaded == null:
			_fail("the saved ItemData did not load back as ItemData")
		elif loaded.item_name != "Editor Sword" or loaded.description != "Saved by the smoke probe." or loaded.price != 7:
			_fail("loaded back %s / %s / %d" % [loaded.item_name, loaded.description, loaded.price])
		DirAccess.remove_absolute(ProjectSettings.globalize_path(path))
	for prop in item.get_property_list():
		if prop.name == "price" and prop.hint != PROPERTY_HINT_RANGE:
			_fail("price has no range hint in the editor")
	_finish()


func _fail(message: String) -> void:
	failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("SMOKE OK")
	else:
		for f in failures:
			print("SMOKE FAIL: " + f)
	get_tree().quit()
