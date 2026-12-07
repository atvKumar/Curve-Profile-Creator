"""G1 smoke check for an installed, enabled CPC development extension.

Run in Blender's Python Console:
    exec(compile(open(r"<checkout>/tests/g1_palette_smoke.py", encoding="utf-8").read(), "g1_palette_smoke.py", "exec"))

Read-only: does not create objects or change settings. Run the visual
and operator regression checks separately. This script is not a release test.
"""
import importlib
import struct
import bpy

matches = [a.module for a in bpy.context.preferences.addons
           if a.module.split(".")[-1] == "curve_profile_creator"]
assert len(matches) == 1, f"Enable exactly one CPC extension: {matches}"
palette = importlib.import_module(matches[0] + ".component_palette")
settings = bpy.context.scene.cpc_settings

assert len(palette.CATALOGUE) == 20  # Includes legacy Simple Scotia.
assert len(palette.VISIBLE_CATALOGUE) == 19
assert 'SIMPLE_SCOTIA' not in {item[1] for item in palette.VISIBLE_CATALOGUE}
assert palette.entry('SIMPLE_SCOTIA') is not None
assert len({item[1] for item in palette.CATALOGUE}) == 20
failures = []
for group, ident, label, _ in palette.CATALOGUE:
    try:
        path = palette.asset_path(ident)
        assert path.is_file(), f"Missing packaged icon {path}"
        data = path.read_bytes()
        assert data[:8] == b"\x89PNG\r\n\x1a\n", "Invalid PNG signature"
        assert struct.unpack(">II", data[16:24]) == (128, 128)
        assert palette.icon_id(ident) > 0, "Preview creation failed"
        field = {"BASIC": "parametric_part", "CONSTRUCTED": "constructed_shape",
                 "ARCH": "arch_component"}[group]
        assert ident in settings.bl_rna.properties[field].enum_items.keys()
        print(f"PASS {ident}: {label}")
    except Exception as exc:
        failures.append(f"{ident}: {exc}")

assert hasattr(settings, "ui_tab")
assert not hasattr(settings, "palette_large_previews")
assert hasattr(bpy.ops.cpc, "draw_profile")
assert hasattr(bpy.types.UILayout, "template_icon")
assert hasattr(bpy.ops.cpc, "select_palette_component")
if failures:
    raise AssertionError("G1 palette failures: " + "; ".join(failures))
print("G1 palette smoke: 20/20 passed; manual UI and modelling tests still required.")
