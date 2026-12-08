// The extension's entry points: Godot calls these when it loads and unloads the plugin.
// Register your classes in register_types.cpp (`python setup.py new-class` does it).

#pragma once

#include <godot_cpp/core/class_db.hpp>

void initialize_gdextension_types(godot::ModuleInitializationLevel p_level);
void uninitialize_gdextension_types(godot::ModuleInitializationLevel p_level);
