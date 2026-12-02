// WARNING: All this code is tested on Godot 4.7.
// On each godot-cpp release, there might be slight changes to the API, but GDExtension ABI is stable.

#pragma once

#include <godot_cpp/classes/node.hpp>
#include <godot_cpp/classes/packed_scene.hpp>
#include <godot_cpp/classes/random_number_generator.hpp>
#include <godot_cpp/classes/resource.hpp>
#include <godot_cpp/variant/typed_array.hpp>

// Note: Using "using namespace" in headers is generally discouraged in professional C++
// to avoid name collisions. However, for a template focused on simplicity, it is acceptable.
using namespace godot;

class ItemData : public Resource {
	GDCLASS(ItemData, Resource)

protected:
	static void _bind_methods();

public:
	// Getters and Setters (public: bound to Godot ClassDB, must be callable from GDScript)
	String get_item_name() const;
	void set_item_name(const String &p_name);

	String get_description() const;
	void set_description(const String &p_description);

	int get_price() const;
	void set_price(int p_price);

	// Demonstration methods
	void spawn_stuff();
	void spawn_custom_scene(Ref<PackedScene> p_scene);
	// Object arguments are bound as `const Variant &`, never `Node *`: a
	// script may pass a node it already freed, and godot-cpp would read a
	// typed pointer before this code could check it (see live_object.hpp).
	// Returns the printed name ("" when nothing was printed).
	String print_node_name(const Variant &p_node);
	void print_resource_name(Ref<Resource> p_res);

	// Array handling. Each returns how many nodes it handled (freed or
	// non-Node entries are skipped: they are read by id, never dereferenced).
	int print_all_node_names(const TypedArray<Node> &p_arr);
	int modify_all_node_names(const TypedArray<Node> &p_arr, const String &p_new_name);
	// Intentionally by-value: this is the "wrong way" teaching demo (extra
	// TypedArray handle + per-element Variant copies vs const-ref above).
	int modify_all_node_names_wrong_way(TypedArray<Node> p_arr, String p_new_name);

	TypedArray<int> create_10k_numbers(int p_min, int p_max);

private:
	// Called `item_name`, not `name`: Resource already has get_name()/set_name()
	// for resource_name, and shadowing it splits state in two.
	String item_name = "Default Item";
	String description = "This is a default item description.";
	int price = 0;
};
