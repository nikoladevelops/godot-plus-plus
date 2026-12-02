@tool
extends Node
## Editor smoke probe (tools/run_editor_smoke.py): every class documented in
## doc_classes/*.xml shows its brief description in the editor's class
## reference (Help), i.e. the docs were compiled into the library the editor
## loaded. A class whose help is empty means: rebuild (the docs compile into
## the library) and reload the project. Prints "SMOKE OK", or
## "SMOKE FAIL: <class>" lines, then quits the editor.
##
## INERT unless the editor was started by the smoke runner (user argument
## --godotpp-editor-smoke). The runner passes the docs folder in
## GODOTPP_DOC_CLASSES (it runs on a copy of test_project).

const RUNNER_FLAG := "--godotpp-editor-smoke"

var frame := 0
var failures: Array = []


func _process(_delta: float) -> void:
	if not Engine.is_editor_hint() or not OS.get_cmdline_user_args().has(RUNNER_FLAG):
		set_process(false)
		return
	frame += 1
	if frame != 30: # the editor's help system is ready by then
		return
	var docs_dir := OS.get_environment("GODOTPP_DOC_CLASSES")
	var checked := 0
	for file in DirAccess.get_files_at(docs_dir):
		if not file.ends_with(".xml"):
			continue
		var parsed := _class_and_brief(docs_dir.path_join(file))
		if parsed.is_empty() or String(parsed[1]).is_empty():
			continue
		checked += 1
		var shown := _help_text(parsed[0])
		var expected: String = String(parsed[1]).substr(0, 40)
		if not shown.contains(expected):
			_fail("%s: the class reference does not show its description (rebuild, then Project > Reload Current Project)" % parsed[0])
	if checked == 0:
		print("SMOKE OK (no documented class to check)")
		get_tree().quit()
		return
	_finish()


## [class name, first line of its brief description] of a doc_classes XML file.
func _class_and_brief(path: String) -> Array:
	var parser := XMLParser.new()
	if parser.open(path) != OK:
		return []
	var name := ""
	var reading_brief := false
	while parser.read() == OK:
		if parser.get_node_type() == XMLParser.NODE_ELEMENT:
			if parser.get_node_name() == "class":
				name = parser.get_named_attribute_value_safe("name")
			reading_brief = parser.get_node_name() == "brief_description"
		elif reading_brief and parser.get_node_type() == XMLParser.NODE_TEXT:
			var text := parser.get_node_data().strip_edges()
			if not text.is_empty():
				return [name, text.split("\n")[0].strip_edges()]
	return [name, ""]


func _help_text(class_name_: String) -> String:
	var se := EditorInterface.get_script_editor()
	se.goto_help("class_name:" + class_name_)
	for rtl in se.find_children("*", "RichTextLabel", true, false):
		var text: String = (rtl as RichTextLabel).get_parsed_text()
		if text.contains(class_name_) and text.contains("Inherits"):
			return text
	return ""


func _fail(message: String) -> void:
	failures.append(message)


func _finish() -> void:
	if failures.is_empty():
		print("SMOKE OK")
	else:
		for f in failures:
			print("SMOKE FAIL: " + f)
	get_tree().quit()
