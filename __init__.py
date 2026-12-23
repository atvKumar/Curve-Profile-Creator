EXTENSION_VERSION = "0.5.1"

from . import user_profiles, properties, connected_transforms, viewport_overlay, operators, profile_optimizer, size_tools, curve_point_tools, dimension_tools, ui


def register():
    print(f"[Curve Profile Creator] loaded v{EXTENSION_VERSION}")
    user_profiles.register()
    properties.register()
    connected_transforms.register()
    operators.register()
    profile_optimizer.register()
    size_tools.register()
    curve_point_tools.register()
    dimension_tools.register()
    ui.register()


def unregister():
    ui.unregister()
    dimension_tools.unregister()
    curve_point_tools.unregister()
    size_tools.unregister()
    profile_optimizer.unregister()
    operators.unregister()
    viewport_overlay.shutdown()
    connected_transforms.unregister()
    properties.unregister()
    user_profiles.unregister()
