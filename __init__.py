EXTENSION_VERSION = "0.6.0"

from . import user_profiles, properties, connected_transforms, viewport_overlay, operators, profile_optimizer, size_tools, curve_point_tools, dimension_tools, curve_conversion, bezier_handle_tools, component_handles, assembly_editor, edge_sets, ui


def register():
    print(f"[Curve Profile Creator] loaded v{EXTENSION_VERSION}")
    user_profiles.register()
    properties.register()
    connected_transforms.register()
    import bpy
    bpy.utils.register_class(component_handles.CPC_OT_ComponentHandles)
    operators.register()
    profile_optimizer.register()
    size_tools.register()
    curve_point_tools.register()
    dimension_tools.register()
    curve_conversion.register()
    bezier_handle_tools.register()
    assembly_editor.register()
    edge_sets.register()
    ui.register()


def unregister():
    ui.unregister()
    edge_sets.unregister()
    assembly_editor.unregister()
    bezier_handle_tools.unregister()
    curve_conversion.unregister()
    dimension_tools.unregister()
    curve_point_tools.unregister()
    size_tools.unregister()
    profile_optimizer.unregister()
    import bpy
    operators.unregister()
    bpy.utils.unregister_class(component_handles.CPC_OT_ComponentHandles)
    component_handles.active=None
    viewport_overlay.shutdown()
    connected_transforms.unregister()
    properties.unregister()
    user_profiles.unregister()
