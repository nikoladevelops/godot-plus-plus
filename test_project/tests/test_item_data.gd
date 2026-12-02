extends ExtensionTest
## ItemData (the template's example class): defaults, every property round
## trip, a refused setter keeps the old value with one exact error, object
## arguments are read by id (a freed node is refused, never dereferenced),
## and the 10k-number helper stays in range. Copy this file for your classes.


func test_defaults() -> void:
	var item := ItemData.new()
	assert_eq(item.item_name, "Default Item")
	assert_eq(item.description, "This is a default item description.")
	assert_eq(item.price, 0)


## A generic sweep: every property ItemData declares reads back what was
## written. New properties are covered without touching this test.
func test_every_property_round_trips() -> void:
	var item := ItemData.new()
	var samples := {TYPE_STRING: "Sword", TYPE_INT: 42, TYPE_FLOAT: 1.5, TYPE_BOOL: true}
	var checked := 0
	for prop in ClassDB.class_get_property_list("ItemData", true):
		if not (prop.usage & PROPERTY_USAGE_EDITOR) or not samples.has(prop.type):
			continue
		item.set(prop.name, samples[prop.type])
		assert_eq(item.get(prop.name), samples[prop.type], "%s round trips" % prop.name)
		checked += 1
	assert_eq(checked, 3, "item_name, description and price were checked")


func test_negative_price_is_refused_and_keeps_the_old_value() -> void:
	var item := ItemData.new()
	item.price = 10
	item.price = -1
	expect_error_sequence(["ItemData: price must be >= 0, keeping the old value."])
	assert_eq(item.price, 10, "old value kept")


func test_price_hint_never_offers_what_the_setter_refuses() -> void:
	for prop in ClassDB.class_get_property_list("ItemData", true):
		if prop.name == "price":
			assert_eq(prop.hint, PROPERTY_HINT_RANGE)
			assert_true(String(prop.hint_string).begins_with("0,"), "the range starts at 0: %s" % prop.hint_string)
			return
	fail_test("price is bound")


func test_print_node_name_returns_the_name() -> void:
	var node: Node = add(Node.new())
	node.name = "Hero"
	assert_eq(ItemData.new().print_node_name(node), "Hero")


## The use-after-free guard: a script variable that outlived its node.
func test_a_freed_node_is_refused_never_read() -> void:
	var item := ItemData.new()
	var node := Node.new()
	node.free()
	assert_eq(item.print_node_name(node), "", "nothing printed")
	expect_error_sequence(["ItemData.print_node_name: node must be a live Node"])
	assert_eq(item.print_node_name(null), "")
	expect_error_sequence(["ItemData.print_node_name: node must be a live Node"])


func test_arrays_skip_freed_nodes() -> void:
	var item := ItemData.new()
	var alive: Node = add(Node.new())
	var gone := Node.new()
	var nodes: Array[Node] = [alive, gone]
	gone.free()
	assert_eq(item.print_all_node_names(nodes), 1, "only the live node is printed")
	assert_eq(item.modify_all_node_names(nodes, "Renamed"), 1)
	assert_eq(alive.name, "Renamed")
	assert_eq(item.modify_all_node_names_wrong_way(nodes, "Again"), 1)
	assert_eq(alive.name, "Again")


func test_create_10k_numbers_stays_in_range() -> void:
	var nums: Array = ItemData.new().create_10k_numbers(5, 10)
	assert_eq(nums.size(), 10000)
	for n in nums:
		if n < 5 or n > 10:
			fail_test("out of range: %d" % n)
			return


func test_create_10k_numbers_swaps_an_inverted_range_with_one_warning() -> void:
	var nums: Array = ItemData.new().create_10k_numbers(10, 5)
	expect_warning_sequence(["create_10k_numbers: min > max, swapping values."])
	assert_eq(nums.size(), 10000)
	assert_true(nums.min() >= 5, "never below the swapped min")
	assert_true(nums.max() <= 10, "never above the swapped max")


func test_spawn_custom_scene_with_null_is_safe() -> void:
	ItemData.new().spawn_custom_scene(null)
	expect_no_errors()
