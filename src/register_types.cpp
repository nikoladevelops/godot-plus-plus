#include "register_types.hpp"

// Include your classes, that you want to expose to Godot
#include "item_data.hpp"

#include <gdextension_interface.h>
#include <godot_cpp/classes/engine.hpp>
#include <godot_cpp/classes/os.hpp>
#include <godot_cpp/core/defs.hpp>
#include <godot_cpp/godot.hpp>
#include <godot_cpp/variant/utility_functions.hpp>

using namespace godot;

// ---------------------------------------------------------------------------
// LOAD CHECK: do not delete. CI and `python setup.py load-check` use it to prove
// that Godot loads this plugin and can call into it on every platform (desktop,
// web, Android, iOS) and in exported games.
//
// - In CI (GITHUB_ACTIONS=true) or with the `-- --godotpp-load-check` command
//   line argument, loading the plugin prints "Plugin successfully loaded on ...".
// - Any script can call it at runtime:
//       Engine.get_singleton("PluginLoadCheck_plugin_name").report()
//   which prints the same line and returns it (tools/runtime_check/main.gd).
//
// It is an internal class: never shown in the editor or the class reference, and
// it costs nothing unless called. Its name carries the plugin name (kept in step by
// `python setup.py rename`), so two plugins made from this template never clash.
// ---------------------------------------------------------------------------
class PluginLoadCheck_plugin_name : public Object {
	GDCLASS(PluginLoadCheck_plugin_name, Object)

protected:
	static void _bind_methods() {
		ClassDB::bind_method(D_METHOD("report"), &PluginLoadCheck_plugin_name::report);
	}

public:
	// "Plugin successfully loaded on Linux (Ubuntu 24.04 LTS), x86_64, Godot 4.7.2-stable (official): plugin_name"
	String report() const {
		OS *os = OS::get_singleton();
		Engine *engine = Engine::get_singleton();
		const Dictionary godot_version = engine->get_version_info();
		String os_version = os->get_version_alias();
		if (os_version.is_empty()) {
			os_version = os->get_version();
		}
		const String details = (os->get_distribution_name() + " " + os_version).strip_edges();
		const String system = details.is_empty() ? os->get_name() : vformat("%s (%s)", os->get_name(), details);
		const String plugin = String(get_class_static()).trim_prefix("PluginLoadCheck_");
		const String line = vformat("Plugin successfully loaded on %s, %s, Godot %s: %s", system,
				engine->get_architecture_name(), godot_version.get("string", "?"), plugin);
		UtilityFunctions::print(line);
		return line;
	}
};

static PluginLoadCheck_plugin_name *load_check = nullptr;

static bool load_check_requested() {
	OS *os = OS::get_singleton();
	return os->get_environment("GITHUB_ACTIONS") == "true" ||
			os->get_cmdline_user_args().has("--godotpp-load-check");
}

void initialize_gdextension_types(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}

	// Register your classes here, so they are available in the Godot editor and engine
	GDREGISTER_CLASS(ItemData)

	// The load check (see above): keep it.
	GDREGISTER_INTERNAL_CLASS(PluginLoadCheck_plugin_name)
	load_check = memnew(PluginLoadCheck_plugin_name);
	Engine::get_singleton()->register_singleton(PluginLoadCheck_plugin_name::get_class_static(), load_check);
	if (load_check_requested()) {
		load_check->report();
	}
}

void uninitialize_gdextension_types(ModuleInitializationLevel p_level) {
	if (p_level != MODULE_INITIALIZATION_LEVEL_SCENE) {
		return;
	}
	if (load_check != nullptr) {
		Engine::get_singleton()->unregister_singleton(PluginLoadCheck_plugin_name::get_class_static());
		memdelete(load_check);
		load_check = nullptr;
	}
}

extern "C" {
// Initialization
GDExtensionBool GDE_EXPORT plugin_name_init(GDExtensionInterfaceGetProcAddress p_get_proc_address, GDExtensionClassLibraryPtr p_library, GDExtensionInitialization *r_initialization) {
	GDExtensionBinding::InitObject init_obj(p_get_proc_address, p_library, r_initialization);
	init_obj.register_initializer(initialize_gdextension_types);
	init_obj.register_terminator(uninitialize_gdextension_types);
	init_obj.set_minimum_library_initialization_level(MODULE_INITIALIZATION_LEVEL_SCENE);

	return init_obj.init();
}
}
