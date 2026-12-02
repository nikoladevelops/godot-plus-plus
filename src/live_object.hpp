#pragma once

// Reading an Object a SCRIPT handed you, safely.
//
// A GDScript variable keeps its Variant after the node it held was freed. If
// a bound method takes `Node *` (or converts a Variant to `Object *` with
// static_cast), godot-cpp reads the object through that dangling pointer
// before your code can check anything: a use-after-free crash in the engine.
// Read the instance id stored in the Variant instead (it never touches the
// object) and resolve it through ObjectDB: a freed object comes back null.
//
// Bind object parameters as `const Variant &` and resolve them with these.

#include <godot_cpp/core/object.hpp>
#include <godot_cpp/variant/variant.hpp>

namespace godot {

// The live Object a Variant holds, or nullptr (not an object, null, or freed).
inline Object *live_object(const Variant &value) {
	if (value.get_type() != Variant::OBJECT) {
		return nullptr;
	}
	const ObjectID id = value;
	return id.is_valid() ? ObjectDB::get_instance(id) : nullptr;
}

// The same, cast to T (nullptr when it is another class).
template <typename T>
inline T *live_object(const Variant &value) {
	return Object::cast_to<T>(live_object(value));
}

} // namespace godot
