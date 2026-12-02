#include "item_data.hpp"
#include "live_object.hpp"
#include <godot_cpp/core/class_db.hpp>
#include <godot_cpp/variant/utility_functions.hpp> // Required for UtilityFunctions::print

using namespace godot;

// Setters and Getters
// Renamed from get_name/set_name: Resource already provides those for
// resource_name, so shadowing them would split state (see header note).
String ItemData::get_item_name() const { return item_name; }
void ItemData::set_item_name(const String &p_name) { item_name = p_name; }

String ItemData::get_description() const { return description; }
void ItemData::set_description(const String &p_description) { description = p_description; }

int ItemData::get_price() const { return price; }
// A setter that refuses bad input says so ONCE, names the class and the
// property, and keeps the old value (tests pin this exact text). A setter that
// silently clamps hides the caller's bug.
void ItemData::set_price(int p_price) {
	if (p_price < 0) {
		UtilityFunctions::push_error("ItemData: price must be >= 0, keeping the old value.");
		return;
	}
	price = p_price;
}

void ItemData::spawn_stuff() {
	// memnew() creates an object. If not added to the scene tree via add_child(),
	// it MUST be manually freed to avoid memory leaks.
	Node *my_node = memnew(Node);
	my_node->set_name(item_name);

	UtilityFunctions::print("Spawned temporary node: ", my_node->get_name());

	// Clean up manually since it was never added to the SceneTree
	memdelete(my_node);
}

void ItemData::spawn_custom_scene(Ref<PackedScene> p_scene) {
	if (p_scene.is_valid()) {
		Node *instance = p_scene->instantiate();
		if (instance) {
			UtilityFunctions::print("Valid instance created!");
			// Demo never adds this to the SceneTree, so queue_free() is wrong:
			// queue_free() only works for nodes inside the tree (it queues via
			// SceneTree::queue_delete). For orphans use memdelete/free directly.
			// If you DO add_child(instance), then use queue_free() instead.
			memdelete(instance);
		}
	} else {
		UtilityFunctions::print("Invalid PackedScene provided!");
	}
}

String ItemData::print_node_name(const Variant &p_node) {
	Node *node = live_object<Node>(p_node);
	if (node == nullptr) {
		UtilityFunctions::push_error("ItemData.print_node_name: node must be a live Node (null and freed objects are not), nothing printed.");
		return String();
	}
	const String node_name = node->get_name();
	UtilityFunctions::print(node_name);
	return node_name;
}

void ItemData::print_resource_name(Ref<Resource> p_res) {
	if (p_res.is_valid()) {
		UtilityFunctions::print(p_res->get_name());
	}
}

int ItemData::print_all_node_names(const TypedArray<Node> &p_arr) {
	int printed = 0;
	for (const Variant &item : p_arr) {
		// By id, never static_cast<Object *>(item): an element may be a node
		// the script already freed.
		Node *actual_node = live_object<Node>(item);
		if (actual_node) {
			UtilityFunctions::print(actual_node->get_name());
			++printed;
		}
	}
	return printed;
}

int ItemData::modify_all_node_names(const TypedArray<Node> &p_arr, const String &p_new_name) {
	int renamed = 0;
	for (const Variant &item : p_arr) {
		Node *actual_node = live_object<Node>(item);
		if (actual_node) {
			actual_node->set_name(p_new_name);
			++renamed;
		}
	}
	return renamed;
}

int ItemData::modify_all_node_names_wrong_way(TypedArray<Node> p_arr, String p_new_name) {
	// Intentionally by-value (teaching demo): copying the TypedArray handle is
	// cheap (CoW) but iterating by value copies every Variant element.
	// Contrast with modify_all_node_names() above (const-ref + const-ref loop).
	int renamed = 0;
	for (Variant item : p_arr) {
		Node *actual_node = live_object<Node>(item);
		if (actual_node) {
			actual_node->set_name(p_new_name);
			++renamed;
		}
	}
	return renamed;
}

TypedArray<int> ItemData::create_10k_numbers(int p_min, int p_max) {
	// Guard inverted range: randi_range() errors/returns 0 otherwise.
	if (p_min > p_max) {
		UtilityFunctions::push_warning("create_10k_numbers: min > max, swapping values.");
		int tmp = p_min;
		p_min = p_max;
		p_max = tmp;
	}
	TypedArray<int> arr;
	arr.resize(10000);

	Ref<RandomNumberGenerator> rng;
	rng.instantiate();
	rng->randomize();

	for (int i = 0; i < 10000; i++) {
		arr[i] = rng->randi_range(p_min, p_max);
	}
	return arr;
}

void ItemData::_bind_methods() {
	ClassDB::bind_method(D_METHOD("get_item_name"), &ItemData::get_item_name);
	ClassDB::bind_method(D_METHOD("set_item_name", "name"), &ItemData::set_item_name);
	ADD_PROPERTY(PropertyInfo(Variant::STRING, "item_name"), "set_item_name", "get_item_name");

	ClassDB::bind_method(D_METHOD("get_description"), &ItemData::get_description);
	ClassDB::bind_method(D_METHOD("set_description", "description"), &ItemData::set_description);
	ADD_PROPERTY(PropertyInfo(Variant::STRING, "description"), "set_description", "get_description");

	ClassDB::bind_method(D_METHOD("get_price"), &ItemData::get_price);
	ClassDB::bind_method(D_METHOD("set_price", "price"), &ItemData::set_price);
	// The hint matches the setter: the inspector never offers what it refuses.
	ADD_PROPERTY(PropertyInfo(Variant::INT, "price", PROPERTY_HINT_RANGE, "0,1000000,1,or_greater"), "set_price", "get_price");

	ClassDB::bind_method(D_METHOD("spawn_stuff"), &ItemData::spawn_stuff);
	ClassDB::bind_method(D_METHOD("spawn_custom_scene", "scene_to_spawn"), &ItemData::spawn_custom_scene);
	ClassDB::bind_method(D_METHOD("print_node_name", "node"), &ItemData::print_node_name);
	ClassDB::bind_method(D_METHOD("print_resource_name", "resource"), &ItemData::print_resource_name);
	ClassDB::bind_method(D_METHOD("print_all_node_names", "arr"), &ItemData::print_all_node_names);
	ClassDB::bind_method(D_METHOD("modify_all_node_names", "arr", "new_name"), &ItemData::modify_all_node_names);
	ClassDB::bind_method(D_METHOD("modify_all_node_names_wrong_way", "arr", "new_name"), &ItemData::modify_all_node_names_wrong_way);
	ClassDB::bind_method(D_METHOD("create_10k_numbers", "min", "max"), &ItemData::create_10k_numbers);
}
