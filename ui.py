import bpy
from bpy.types import Operator, Panel
from bpy.props import StringProperty

from . import architectural_components, architectural_recipes, compound_geometry, placement_parameters, primitives, user_profiles, viewport_overlay
from . import EXTENSION_VERSION, component_palette, viewport_semantics, geometry, profile_optimizer


def _section_header(box, settings, prop_name, label, icon):
    expanded = bool(getattr(settings, prop_name))
    row = box.row(align=True)
    row.prop(
        settings,
        prop_name,
        text=label,
        icon='TRIA_DOWN' if expanded else 'TRIA_RIGHT',
        emboss=False,
    )
    row.label(text="", icon=icon)
    return expanded


def _disclosure(layout, owner, prop_name, label):
    expanded = bool(getattr(owner, prop_name))
    row = layout.row(align=True)
    row.prop(
        owner,
        prop_name,
        text=label,
        icon='TRIA_DOWN' if expanded else 'TRIA_RIGHT',
        emboss=False,
    )
    return expanded


def _draw_arc_intent(layout, primitive_id):
    if primitive_id == 'OVOLO':
        info = layout.row()
        info.enabled = False
        info.label(text="Convex • projecting arc")
    elif primitive_id == 'CAVETTO':
        info = layout.row()
        info.enabled = False
        info.label(text="Concave • recessed / hollow arc")


def _draw_primitive_params(layout, owner, primitive_id, prefix="parametric_"):
    """Draw one CPC primitive parameter surface for settings or an Object."""
    def prop(name, text=None, **kwargs):
        layout.prop(owner, prefix + name, text=text or "", **kwargs)

    if primitive_id == 'LINE':
        prop("width", "Length")
        return

    if primitive_id in {'OVOLO', 'CAVETTO', 'TORUS'}:
        prop("arc_construction_mode", "Construction")
        mode = getattr(owner, prefix + "arc_construction_mode")
        if mode == 'ARC_DEPTH':
            row = layout.row(align=True)
            row.prop(owner, prefix + "width", text="Chord")
            row.prop(owner, prefix + "arc_depth", text="Depth")
            radius = layout.row()
            radius.enabled = False
            radius.prop(owner, prefix + "arc_radius", text="Radius")
            if primitive_id == 'TORUS':
                hint = layout.row()
                hint.enabled = False
                hint.label(text="Depth = Chord / 2 gives a true semicircle")
        else:
            prop("shape_mode", "Arc Shape")
            row = layout.row(align=True)
            row.prop(owner, prefix + "width", text="Width")
            if getattr(owner, prefix + "shape_mode") == 'ELLIPSE':
                row.prop(owner, prefix + "height", text="Height")
            prop("fullness", "Fullness")
        return

    if primitive_id in {'CYMA_RECTA', 'CYMA_REVERSA'}:
        prop("arc_construction_mode", "Construction")
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Width")
        row.prop(owner, prefix + "height", text="Height")
        if getattr(owner, prefix + "arc_construction_mode") == 'ARC_DEPTH':
            prop("arc_depth", "Primary Arc Depth")
            info = layout.row()
            info.enabled = False
            info.label(text="Circular biarc • G1 join • companion lobe is derived")
        else:
            prop("bias", "Bias")
            row = layout.row(align=True)
            row.prop(owner, prefix + "concave_fullness", text="Concave")
            row.prop(owner, prefix + "convex_fullness", text="Convex")


def _draw_outer_extensions(layout,owner,prefix):
    box=layout.box()
    box.label(text="End Fillets / Extensions")
    row=box.row(align=True)
    row.prop(owner,prefix+"start_enabled",text="Start")
    row.prop(owner,prefix+"end_enabled",text="End")
    box.prop(owner,prefix+"equal_fillets",text="Equal Lengths")
    if getattr(owner,prefix+"equal_fillets"):
        box.prop(owner,prefix+"fillet_a",text="Fillet Length")
    else:
        row=box.row(align=True)
        row.prop(owner,prefix+"fillet_a",text="Start Length")
        row.prop(owner,prefix+"fillet_b",text="End Length")
    for side in ("start","end"):
        box.prop(owner,prefix+side+"_direction",text=side.title()+" Direction")
        if getattr(owner,prefix+side+"_direction")=="CUSTOM":
            box.prop(owner,prefix+side+"_angle",text=side.title()+" Angle")
    box.label(text="U/I Toggle • F/J Length • Q Equal")
    box.label(text="F/J again: Start/End Angle")
    box.label(text="G/B Direction • Shift reverse")


def _draw_arch_params(layout, owner, component_id, prefix="arch_"):
    """Draw the curated packed public parameters for one Architectural Component."""
    def prop(name, text=None, **kwargs):
        layout.prop(owner, prefix + name, text=text or "", **kwargs)

    from . import semantic_paths
    outer=component_id in semantic_paths.EXTENSION_IDS
    component_id=semantic_paths.WRAPPED.get(component_id,component_id)
    if outer and component_id=="LINE":
        prop("width","Length")
        _draw_outer_extensions(layout,owner,prefix)
        return
    if component_id == "STEP_PROFILE":
        prop("step_count","Steps")
        prop("equal_steps","Equal Steps")
        if not getattr(owner,prefix+"equal_steps"):
            prop("step_index","Edit Step")
        row=layout.row(align=True)
        row.prop(owner,prefix+"step_tread",text="Tread")
        row.prop(owner,prefix+"step_rise",text="Rise")
        prop("nose_mode","Nosing")
        if getattr(owner,prefix+"nose_mode")!="NONE":
            prop("nose_projection","Projection")
            prop("nose_depth","Nose Depth")
        layout.label(text="W/H tread/rise • N count • K index")
        layout.label(text="D/F nose size • M nose type • Shift+Q equal")
        if outer: _draw_outer_extensions(layout,owner,prefix)
        return
    if component_id == "QUIRK_BEAD":
        prop("width","Bead Chord")
        prop("arc_depth","Bead Projection")
        prop("quirk_mode","Quirks")
        prop("equal_quirks","Equal Quirks")
        mode=getattr(owner,prefix+"quirk_mode")
        equal=getattr(owner,prefix+"equal_quirks")
        if equal:
            if mode!="NONE":
                row=layout.row(align=True)
                row.prop(owner,prefix+"quirk_start_width",text="Width")
                row.prop(owner,prefix+"quirk_start_depth",text="Depth")
            layout.label(text="F/J: Equal Width/Depth")
        else:
            for side in ("start","end"):
                if mode in {"BOTH",side.upper()}:
                    row=layout.row(align=True)
                    row.prop(owner,prefix+"quirk_"+side+"_width",text=side.title()+" Width")
                    row.prop(owner,prefix+"quirk_"+side+"_depth",text="Depth")
            layout.label(text="F/J Start • H/T End")
        layout.label(text="W/D bead • Shift+Q Equal • M mode")
        if outer: _draw_outer_extensions(layout,owner,prefix)
        return
    fillet_components = {
        'OVOLO_FILLETS', 'CAVETTO_FILLETS',
        'CYMA_RECTA_FILLETS', 'CYMA_REVERSA_FILLETS',
    } | set(semantic_paths.CORES)
    quarter_components = {'OVOLO_FILLETS', 'CAVETTO_FILLETS','OVOLO_PROFILE','CAVETTO_PROFILE','TORUS_PROFILE'}
    cyma_components = {'CYMA_RECTA_FILLETS', 'CYMA_REVERSA_FILLETS','CYMA_RECTA_PROFILE','CYMA_REVERSA_PROFILE'}
    fascia_components = {'FASCIA_OVOLO_FILLET', 'FASCIA_CAVETTO_FILLET'}
    arc_depth_components = quarter_components | fascia_components | {'SIMPLE_SCOTIA'}

    if component_id == 'CHAMFER':
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Run")
        row.prop(owner, prefix + "height", text="Rise")
        if not outer:
            prop("fillet_a", "Fillet")
            hint = layout.row()
            hint.enabled = False
            hint.label(text="Equal horizontal fillets • diagonal angle derived from Run/Rise")

    if component_id == 'V_GROOVE':
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Width")
        row.prop(owner, prefix + "height", text="Depth")
        hint = layout.row()
        hint.enabled = False
        hint.label(text="Centered V • both flank angles derived from local points")

    if component_id == 'REBATE':
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Width")
        row.prop(owner, prefix + "height", text="Depth")
        hint = layout.row()
        hint.enabled = False
        hint.label(text="Three-line rectangular recess • no stored child angles")

    if component_id in arc_depth_components:
        prop("arc_construction_mode", "Construction")
        if component_id in semantic_paths.CORES and getattr(owner,prefix+"arc_construction_mode")=="FULLNESS":
            prop("shape_mode","Shape")
        if getattr(owner, prefix + "arc_construction_mode") == 'ARC_DEPTH':
            row = layout.row(align=True)
            row.prop(owner, prefix + "width", text="Chord")
            row.prop(owner, prefix + "arc_depth", text="Depth")
            radius = layout.row()
            radius.enabled = False
            radius.prop(owner, prefix + "arc_radius", text="Radius")
        else:
            row = layout.row(align=True)
            row.prop(owner, prefix + "width", text="Width")
            row.prop(owner, prefix + "height", text="Height")
            prop("fullness", "Fullness")

    if component_id in cyma_components:
        prop("arc_construction_mode", "Construction")
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Width")
        row.prop(owner, prefix + "height", text="Height")
        if getattr(owner, prefix + "arc_construction_mode") == 'ARC_DEPTH':
            prop("arc_depth", "Primary Arc Depth")
            info = layout.row()
            info.enabled = False
            info.label(text="Circular biarc • G1 join • companion lobe is derived")
        else:
            prop("bias", "Cyma Bias")
            row = layout.row(align=True)
            row.prop(owner, prefix + "concave_fullness", text="Concave")
            row.prop(owner, prefix + "convex_fullness", text="Convex")

    if component_id in fillet_components and not outer:
        prop("equal_fillets", "Equal Fillets")
        if getattr(owner, prefix + "equal_fillets"):
            prop("fillet_a", "Fillet")
        else:
            row = layout.row(align=True)
            row.prop(owner, prefix + "fillet_a", text="Start Fillet")
            row.prop(owner, prefix + "fillet_b", text="End Fillet")

    if component_id in fascia_components:
        prop("fascia", "Start Fascia")
        prop("fillet_a", "End Fillet")

    if component_id in architectural_recipes.DIRECTIONAL_COMPONENTS and not outer:
        directions = layout.column(align=True)
        directions.label(text="Extension Directions (Local)")
        directions.label(text="G: Start direction • B: End direction")
        directions.label(text="F: Start length • J: End length")
        if component_id in architectural_recipes.FILLET_PAIR_COMPONENTS:
            directions.label(text="Q: Equal lengths • J unlinks on edit")
        for side in ("start", "end"):
            directions.prop(owner, prefix + side + "_direction", text=side.title())
            if getattr(owner, prefix + side + "_direction") == 'CUSTOM':
                directions.prop(owner, prefix + side + "_angle", text="Angle")

    if component_id == 'NOSE_COVE':
        prop("arc_construction_mode", "Construction")
        if getattr(owner, prefix + "arc_construction_mode") == 'ARC_DEPTH':
            row = layout.row(align=True)
            row.prop(owner, prefix + "width", text="Nose Chord")
            row.prop(owner, prefix + "arc_depth", text="Nose Depth")
            radius = layout.row()
            radius.enabled = False
            radius.prop(owner, prefix + "arc_radius", text="Nose Radius")

            row = layout.row(align=True)
            row.prop(owner, prefix + "secondary_width", text="Cove Chord")
            row.prop(owner, prefix + "secondary_arc_depth", text="Cove Depth")
            radius = layout.row()
            radius.enabled = False
            radius.prop(owner, prefix + "secondary_arc_radius", text="Cove Radius")

            hint = layout.row()
            hint.enabled = False
            hint.label(text="New Nose default: Depth = Chord / 2 (true half-round)")
        else:
            # Fullness remains the alternate construction mode.
            row = layout.row(align=True)
            row.prop(owner, prefix + "width", text="Nose Width")
            row.prop(owner, prefix + "fullness", text="Nose Fullness")
            row = layout.row(align=True)
            row.prop(owner, prefix + "secondary_width", text="Cove Width")
            row.prop(owner, prefix + "secondary_height", text="Cove Height")
            prop("secondary_fullness", "Cove Fullness")

    if component_id == 'CLASSICAL_SCOTIA':
        prop("scotia_mode", "Scotia Construction")
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Projection")
        row.prop(owner, prefix + "height", text="Height")
        if getattr(owner, prefix+"scotia_mode") == 'OPTICAL':
            for point in ("p1", "p2"):
                row = layout.row(align=True)
                row.prop(owner, prefix+"scotia_"+point+"_x", text=point.upper()+" X")
                row.prop(owner, prefix+"scotia_"+point+"_y", text=point.upper()+" Y")
            row = layout.row(align=True)
            row.prop(owner, prefix+"scotia_start_tension", text="Start Tension")
            row.prop(owner, prefix+"scotia_end_tension", text="End Tension")
            layout.label(text="D/F: P1 X/Y • J/K: P2 X/Y")
            layout.label(text="L: Start Tension • T: End Tension")
            if prefix == "cpc_arch_":
                try:
                    import json
                    warning = json.loads(owner.get("cpc_parameters", "{}")).get("scotia_warning", "")
                    if warning:
                        layout.label(text=warning, icon='ERROR')
                except Exception:
                    pass
        else:
            prop("arc_construction_mode", "Construction")
            try:
                solution = compound_geometry.solve_classical_scotia(
                    float(getattr(owner, prefix+"height")),
                    float(getattr(owner, prefix+"width")))
                layout.label(text=f"Lower : Upper radius = {solution.radius_ratio:.2f} : 1")
            except Exception:
                pass
            if getattr(owner, prefix+"arc_construction_mode") == 'FULLNESS':
                row = layout.row(align=True)
                row.prop(owner, prefix+"fullness", text="Upper Fullness")
                row.prop(owner, prefix+"secondary_fullness", text="Lower Fullness")
            else:
                layout.label(text="Two quarter circles • G1 join")

    if component_id == 'SINGLE_STEP':
        row = layout.row(align=True)
        row.prop(owner, prefix + "tread1", text="Tread")
        row.prop(owner, prefix + "rise1", text="Rise")

    if component_id == 'DOUBLE_STEP':
        prop("equal_steps", "Equal Steps")
        row = layout.row(align=True)
        row.prop(owner, prefix + "tread1", text="Tread 1")
        row.prop(owner, prefix + "rise1", text="Rise 1")
        if not getattr(owner, prefix + "equal_steps"):
            row = layout.row(align=True)
            row.prop(owner, prefix + "tread2", text="Tread 2")
            row.prop(owner, prefix + "rise2", text="Rise 2")

    if outer: _draw_outer_extensions(layout,owner,prefix)


def _selected_cpc_part(context):
    obj = context.object
    if not obj or obj.type != 'CURVE':
        return None
    if (
        not obj.get("cpc_part")
        or not (obj.get("cpc_parametric") or obj.get("cpc_custom_bezier"))
        or obj.get("cpc_preview")
    ):
        return None
    return obj


class CPC_OT_SelectPaletteComponent(Operator):
    bl_idname = "cpc.select_palette_component"
    bl_label = "Select Component"
    bl_options = {'INTERNAL'}

    component_id: StringProperty(options={'HIDDEN'})

    @classmethod
    def description(cls, context, properties):
        item = component_palette.entry(properties.component_id)
        return f"{item[2]} — {item[3]}" if item else cls.bl_label

    def execute(self, context):
        item = component_palette.entry(self.component_id)
        if not item:
            self.report({'ERROR'}, "Unknown CPC component")
            return {'CANCELLED'}
        group, ident, _, _ = item
        settings = context.scene.cpc_settings
        field = {'BASIC': 'parametric_part',
                 'CONSTRUCTED': 'constructed_shape',
                 'ARCH': 'arch_component'}[group]
        if settings.construction_kind != group:
            settings.construction_kind = group
        if getattr(settings, field) != ident:
            setattr(settings, field, ident)
        addon = context.preferences.addons.get(__package__)
        owner = addon.preferences if addon and hasattr(addon.preferences,"auto_place") else settings
        if owner.auto_place and not viewport_overlay.interaction_active():
            # Launch the same modal used by the existing Place Component button.
            op = bpy.ops.cpc.place_part if group=='BASIC' else bpy.ops.cpc.place_architectural_component
            if op.poll():
                result=op('INVOKE_DEFAULT')
                if 'CANCELLED' in result:
                    return {'CANCELLED'}
        return {'FINISHED'}


class CPC_OT_ManualEditComponent(Operator):
    bl_idname = "cpc.manual_edit_component"
    bl_label = "Manual Edit Selected Component"
    bl_description = "Open native numeric controls for the selected CPC component; changes apply live"
    bl_options = {'INTERNAL'}

    @classmethod
    def poll(cls, context):
        obj = _selected_cpc_part(context)
        return bool(context.mode == 'OBJECT' and obj and obj.get("cpc_parametric")
                    and not viewport_overlay.dimension_edit_active())

    def invoke(self, context, event):
        self._target = context.object
        return context.window_manager.invoke_popup(self, width=390)

    def draw(self, context):
        obj = getattr(self,"_target",None)
        layout = self.layout
        if not obj or obj != context.object or not viewport_semantics.target_kind(obj):
            layout.label(text="Select a CPC component again",icon='INFO')
            return
        controller = architectural_components.controller_for(obj) if obj.get("cpc_arch_instance_id") else None
        params = layout.column(align=True)
        params.use_property_split = True
        if controller:
            component_id = str(controller.get("cpc_arch_component_id",""))
            layout.label(text=str(controller.get("cpc_arch_component_name",component_id)),icon='CURVE_DATA')
            _draw_arch_params(params,controller,component_id,prefix="cpc_arch_")
        else:
            primitive_id = str(obj.get("cpc_primitive_id","LINE"))
            layout.label(text=str(obj.get("cpc_primitive_name",primitive_id)),icon='CURVE_DATA')
            _draw_primitive_params(params,obj,primitive_id,prefix="cpc_param_")
            if primitive_id == 'CLASSICAL_SCOTIA':
                params.prop(obj,"cpc_param_width",text="Projection")
                params.prop(obj,"cpc_param_height",text="Height")
        params.prop(obj,"cpc_part_rotation",text="Rotation")
        row = layout.row(align=True)
        row.label(text="Edit Anchor")
        for anchor,label in ((0,"Start"),(1,"End")):
            op = row.operator("cpc.set_edit_anchor",text=label,
                              depress=int(obj.get("cpc_anchor_index",0))==anchor)
            op.anchor=anchor
        layout.prop(context.scene.cpc_settings,"maintain_connected_parts",text="Maintain Connected Parts")
        layout.label(text="Live edits • click outside to close",icon='INFO')

    def execute(self, context):
        return {'FINISHED'}


class CPC_PT_Main(Panel):
    bl_label = "Curve Profile Creator"
    bl_idname = "CPC_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Profile"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.cpc_settings
        row = layout.row(align=True)
        row.label(text=f"Curve Profile Creator {EXTENSION_VERSION}", icon='INFO')
        row.prop(settings, "viewport_guides", text="", icon='OVERLAY', toggle=True)

        addon = context.preferences.addons.get(__package__)
        owner = addon.preferences if addon and hasattr(addon.preferences, "ui_tab") else settings
        layout.prop(owner, "ui_tab", expand=True)
        if owner.ui_tab == 'BUILD':
            selected = _selected_cpc_part(context)
            if selected and selected.get("cpc_parametric"):
                row = layout.row(align=True)
                row.operator("cpc.manual_edit_component",text="Manual Edit Selected",icon='PREFERENCES')
                if viewport_overlay.dimension_edit_active():
                    row.operator("cpc.viewport_dimension_edit",text="Exit E",icon='CANCEL')
            self._draw_construction(layout, context, settings)
            self._draw_build(layout, context, settings)
        elif owner.ui_tab == 'LIBRARY':
            self._draw_user_profiles(layout, context, settings)
        else:
            self._draw_sweep(layout, context, settings)
            self._draw_optimizer(layout, context, settings)

    def _draw_construction(self, layout, context, settings):
        box = layout.box()
        header = box.row(align=True)
        header.label(text="Components", icon='CURVE_BEZCURVE')
        addon = context.preferences.addons.get(__package__)
        owner = addon.preferences if addon and hasattr(addon.preferences,"auto_place") else settings
        header.prop(owner,"auto_place",text="Auto Place",toggle=True)
        shortcut = getattr(owner,"repeat_shortcut","SHIFT_R")
        label = {"SHIFT_R":"Shift+R","SPACE":"Space","SHIFT_SPACE":"Shift+Space","NONE":""}.get(shortcut,"")
        box.operator("cpc.repeat_along_tangent",
                     text="Repeat Along Tangent"+(f" ({label})" if label else ""),icon='DUPLICATE')
        field = {'BASIC': 'parametric_part',
                 'CONSTRUCTED': 'constructed_shape',
                 'ARCH': 'arch_component'}[settings.construction_kind]
        part = getattr(settings, field)
        grid = box.grid_flow(row_major=True, columns=0, even_columns=True,
                             even_rows=True, align=True)
        # Native operator icons are drawn at Blender's normal icon size.
        # Use actual large preview widgets in the gallery, with a native
        # selection button under each preview (template_icon is display-only).
        short_labels = {
            'LINE': "Line", 'OVOLO': "Ovolo", 'CAVETTO': "Cavetto",
            'TORUS': "Torus", 'CYMA_RECTA': "Cyma R.",
            'CYMA_REVERSA': "Cyma Rev.", 'CHAMFER': "Chamfer",
            'V_GROOVE': "V-Groove", 'REBATE': "Rebate",
            'SINGLE_STEP': "1 Step", 'DOUBLE_STEP': "2 Steps",
            'OVOLO_FILLETS': "Ovolo + F", 'CAVETTO_FILLETS': "Cove + F",
            'CYMA_RECTA_FILLETS': "Cyma R + F", 'CYMA_REVERSA_FILLETS': "Rev. + F",
            'FASCIA_OVOLO_FILLET': "Fascia + O", 'FASCIA_CAVETTO_FILLET': "Fascia + C",
            'NOSE_COVE': "Nose/Cove", 'CLASSICAL_SCOTIA': "Scotia",
            'OVOLO_PROFILE': "Ovolo", 'CAVETTO_PROFILE': "Cavetto", 'TORUS_PROFILE': "Torus",
            'CYMA_RECTA_PROFILE': "Cyma R.", 'CYMA_REVERSA_PROFILE': "Cyma Rev.",
            'QUIRK_BEAD': "Quirk Bead", 'STEP_PROFILE': "Step",
            'LINE_PROFILE':"Line",'CHAMFER_PROFILE':"Chamfer",'V_GROOVE_PROFILE':"V-Groove",
            'REBATE_PROFILE':"Rebate",'NOSE_COVE_PROFILE':"Nose/Cove",'SCOTIA_PROFILE':"Scotia",
        }
        for group, ident, label, _ in component_palette.VISIBLE_CATALOGUE:
            icon_id = component_palette.icon_id(ident)
            selected = group == settings.construction_kind and ident == part
            cell = grid.column(align=True)
            if icon_id:
                image = cell.row(align=True)
                image.alignment = 'CENTER'
                image.template_icon(icon_value=icon_id, scale=2.6)
            else:
                cell.label(text="Preview missing", icon='ERROR')
            action = cell.row(align=True)
            action.scale_y = 0.85
            op = action.operator(
                "cpc.select_palette_component",
                text=short_labels.get(ident, label),
                depress=selected,
            )
            op.component_id = ident
        box.operator("cpc.draw_profile", text="Draw Profile", icon='CURVE_BEZCURVE')
        # Keep the existing native workflow until the new Draw tool is validated.
        row = box.row(align=True)
        row.operator("cpc.add_custom_bezier", text="Add Bézier", icon='CURVE_BEZCURVE')
        row.operator("cpc.adopt_bezier_part", text="Adopt Bézier", icon='OUTLINER_OB_CURVE')

        selected = component_palette.entry(part)
        box.label(text=selected[2] if selected else part)
        params = box.column(align=True)
        if settings.construction_kind in {'ARCH', 'CONSTRUCTED'}:
            _draw_arch_params(params, settings, part, prefix="arch_")
            box.operator("cpc.place_architectural_component", text="Place Component", icon='ADD')
        else:
            _draw_primitive_params(params, settings, part, prefix="parametric_")
            box.operator("cpc.place_part", text="Place Component", icon='ADD')

        snap = box.column(align=True)
        snap.label(text="Snapping", icon='SNAP_ON')
        row = snap.row(align=True)
        row.prop(settings, "snap_grid", text="Grid", toggle=True)
        row.prop(settings, "snap_endpoints", text="End", toggle=True)
        row.prop(settings, "snap_tangents", text="Tan", toggle=True)
        row.prop(settings, "snap_midpoints", text="Mid", toggle=True)
        if settings.snap_grid:
            snap.prop(settings, "snap_grid_spacing", text="Spacing")
        if _disclosure(box, settings, "show_placement_advanced", "Placement Settings"):
            advanced = box.box()
            row = advanced.row(align=True)
            row.prop(settings, "snap_pixels", text="Snap Radius")
            row.prop(settings, "rotation_snap_degrees", text="Rotation Snap°")
            advanced.label(text="Priority: endpoints → tangents → midpoints → grid")
            advanced.label(text="Tab endpoint • X/Y flip • Wheel scale • A auto-align • R rotate")
            if settings.construction_kind in {'ARCH', 'CONSTRUCTED'}:
                component_id = settings.constructed_shape if settings.construction_kind == 'CONSTRUCTED' else settings.arch_component
                param_map = placement_parameters.architectural_parameters(
                    component_id,
                    architectural_components.scene_parameters(settings, component_id),
                )
            else:
                param_map = placement_parameters.basic_parameters(
                    settings.parametric_part,
                    arc_mode=settings.parametric_arc_construction_mode,
                    shape_mode=settings.parametric_shape_mode,
                )
            shortcut_text = placement_parameters.shortcut_text(param_map)
            if shortcut_text:
                advanced.label(text=shortcut_text + " • LMB commit • Esc cancel")
            note = advanced.row()
            note.enabled = False
            note.label(text="Only semantic parameters valid for the selected component are shown")

    def _draw_selected_part(self, box, context, settings, selected):
        if selected.get("cpc_custom_bezier"):
            selected_box = box.box()
            selected_box.label(text=f"Selected Part • Custom Bézier • {selected.name}", icon='OUTLINER_OB_CURVE')
            note = selected_box.row()
            note.enabled = False
            note.label(text="Native Blender control points + handles • first point is CPC local origin")
            note = selected_box.row()
            note.enabled = False
            note.label(text="Tab/Edit Mode to reshape • CPC preserves entry/exit connectivity")
            selected_box.prop(settings, "maintain_connected_parts", text="Maintain Connected Parts")
            selected_box.operator(
                "cpc.reconnect_touching_endpoints",
                text="Reconnect Touching Endpoints",
                icon='AUTOMERGE_ON',
            )
            return

        primitive_id = str(selected.get("cpc_primitive_id", "LINE"))
        primitive_name = str(selected.get("cpc_primitive_name", primitive_id))
        role = str(selected.get("cpc_role", "") or "").replace('_', ' ').title()
        arch_controller = architectural_components.controller_for(selected) if selected.get("cpc_arch_instance_id") else None

        selected_box = box.box()
        title = role or primitive_name
        if arch_controller:
            group_parts = architectural_components.instance_parts(arch_controller)
            index = int(selected.get("cpc_arch_part_index", 0)) + 1
            selected_box.label(text=f"Selected Part • {title} • {index}/{len(group_parts)}", icon='ORIENTATION_LOCAL')
        else:
            selected_box.label(text=f"Selected Part • {primitive_name}", icon='ORIENTATION_LOCAL')
            _draw_arc_intent(selected_box, primitive_id)
            _draw_primitive_params(selected_box, selected, primitive_id, prefix="cpc_param_")

        # One interaction surface for semantic viewport dimensions + units.
        row = selected_box.row(align=True)
        if viewport_overlay.dimension_edit_active():
            row.operator("cpc.viewport_dimension_edit", text="Viewport Semantic Edit Active (E)", icon='CHECKMARK')
        else:
            row.operator("cpc.viewport_dimension_edit", text="Edit Semantics in Viewport (E)", icon='EDITMODE_HLT')
        row.prop(settings, "viewport_unit_mode", text="")
        if settings.viewport_unit_mode == 'ARCH':
            row.prop(settings, "imperial_fraction_denominator", text="")

        # Universal CPC edit-anchor + rotation surface. The chosen endpoint stays
        # fixed for semantic dimensions and CPC Part Rotation; the opposite
        # endpoint-junction side follows.
        row = selected_box.row(align=True)
        row.label(text="Edit Anchor")
        op = row.operator(
            "cpc.set_edit_anchor",
            text="Start ✓" if int(selected.get("cpc_anchor_index", 0)) == 0 else "Start",
        )
        op.anchor = 0
        op = row.operator(
            "cpc.set_edit_anchor",
            text="End ✓" if int(selected.get("cpc_anchor_index", 0)) == 1 else "End",
        )
        op.anchor = 1

        gesture_row = selected_box.row(align=True)
        gesture_row.operator("cpc.component_rotate", text="Rotate")
        gesture_row.operator("cpc.component_resize", text="Size")
        selected_box.prop(selected, "cpc_part_rotation", text="Rotation")
        snap = float(settings.rotation_snap_degrees)
        row = selected_box.row(align=True)
        op = row.operator("cpc.adjust_part_rotation", text=f"−{snap:g}°")
        op.action = 'NEGATIVE'
        op = row.operator("cpc.adjust_part_rotation", text="Reset")
        op.action = 'RESET'
        op = row.operator("cpc.adjust_part_rotation", text=f"+{snap:g}°")
        op.action = 'POSITIVE'

        anchor_name = "End" if int(selected.get("cpc_anchor_index", 0)) else "Start"
        connected_count = primitives.connected_moving_side_count(selected)
        info = selected_box.row()
        info.enabled = False
        suffix = f" • {connected_count} on moving side" if connected_count else ""
        info.label(text=f"{anchor_name} Edit Anchor fixed{suffix}")

        # Packed geometry remains contextual; child geometry itself is not exposed
        # as a second competing edit surface.
        if arch_controller:
            component_id = str(arch_controller.get("cpc_arch_component_id", ""))
            component_name = str(arch_controller.get("cpc_arch_component_name", component_id))
            group = str(arch_controller.get("cpc_component_group", "") or "")
            if not group:
                group = architectural_recipes.component_group(component_id)
            group_label = "Constructed Shape" if group == "CONSTRUCTED" else "Architectural Component"
            if _disclosure(selected_box, settings, "show_arch_component_parameters", f"Manual Edit • {component_name}"):
                packed = selected_box.box()
                _draw_arch_params(packed, arch_controller, component_id, prefix="cpc_arch_")
                note = packed.row()
                note.enabled = False
                note.label(text="Packed regeneration • selected Edit Anchor respected")

        selected_box.prop(settings, "maintain_connected_parts", text="Maintain Connected Parts")
        selected_box.operator(
            "cpc.reconnect_touching_endpoints",
            text="Reconnect Touching Endpoints",
            icon='AUTOMERGE_ON',
        )

    def _draw_build(self, layout, context, settings):
        box = layout.box()
        box.label(text="Profile", icon='MOD_CURVE')

        selected = _selected_cpc_part(context)
        if selected:
            self._draw_selected_part(box, context, settings, selected)
            assembly = box.box()
            assembly.label(text="Component Assembly", icon='MOD_MIRROR')
            if selected.get("cpc_custom_bezier"):
                row = assembly.row(align=True)
                row.label(text="Edit Anchor")
                row.operator("cpc.set_edit_anchor", text="Start ✓" if not selected.get("cpc_anchor_index", 0) else "Start").anchor = 0
                row.operator("cpc.set_edit_anchor", text="End ✓" if selected.get("cpc_anchor_index", 0) else "End").anchor = 1
            row = assembly.row(align=True)
            row.operator("cpc.component_assembly", text="Duplicate Selected", icon='DUPLICATE').action = 'DUPLICATE'
            row.operator("cpc.component_assembly", text="Detach").action = 'DETACH'
            row = assembly.row(align=True)
            row.operator("cpc.component_assembly", text="Flip X").action = 'FLIP_X'
            row.operator("cpc.component_assembly", text="Flip Y").action = 'FLIP_Y'
            row = assembly.row(align=True)
            row.operator("cpc.component_assembly", text="Mirror X").action = 'MIRROR_X'
            row.operator("cpc.component_assembly", text="Mirror Y").action = 'MIRROR_Y'
            assembly.operator("cpc.component_assembly", text="Snap Anchor to Cursor", icon='PIVOT_CURSOR').action = 'CURSOR'
            assembly.label(text="Active Edit Anchor = pivot", icon='INFO')
        else:
            info = box.row()
            info.enabled = False
            info.label(text="Select a CPC construction part to edit it")

        editing_profile_id = str(getattr(settings, "editing_profile_id", "") or "").strip()
        if editing_profile_id:
            profile = settings.active_profile
            status = box.row()
            status.label(text=f"Editing: {profile.name if profile else 'Committed Profile'}", icon='OUTLINER_OB_CURVE')

        # Profile actions stay together and prominent.
        row = box.row(align=True)
        row.operator("cpc.delete_last_part", text="Delete Last", icon='REMOVE')
        row.operator("cpc.clear_parts", text="Clear", icon='TRASH')

        if editing_profile_id:
            row = box.row(align=True)
            row.operator("cpc.commit_profile", text="Recommit Profile", icon='CHECKMARK')
            row.operator("cpc.cancel_profile_edit", text="Cancel", icon='CANCEL')
        else:
            box.operator("cpc.commit_profile", text="Commit Profile", icon='CHECKMARK')
            profile = settings.active_profile
            if profile and profile.get("cpc_recipe_json"):
                box.operator("cpc.reopen_profile", text="Edit Active Profile", icon='OUTLINER_OB_CURVE')

        if _disclosure(box, settings, "show_commit_advanced", "Commit / Utilities"):
            advanced = box.box()
            advanced.prop(settings, "preserve_bezier", text="Preserve Bézier")
            row = advanced.row(align=True)
            if settings.preserve_bezier:
                row.prop(settings, "merge_tolerance", text="Merge Tolerance")
            else:
                row.prop(settings, "sample_resolution", text="Resolution")
                row.prop(settings, "merge_tolerance", text="Merge")
            row = advanced.row(align=True)
            row.operator("cpc.show_parts", text="Show Parts", icon='HIDE_OFF')
            row.operator("cpc.use_selected_profile", text="Use Selected Profile", icon='EYEDROPPER')
            advanced.operator(
                "cpc.reconnect_touching_endpoints",
                text="Reconnect Touching Endpoints",
                icon='AUTOMERGE_ON',
            )

    def _draw_user_profiles(self, layout, context, settings):
        box = layout.box()
        box.label(text="User Profiles", icon='ASSET_MANAGER')

        source = context.object if context.object and context.object.type == 'CURVE' and not context.object.get("cpc_part") else settings.active_profile
        if source:
            preset_type, reason = user_profiles.profile_type_for_save(source)
            status = box.row()
            status.enabled = False
            label = "Save source: Editable CPC" if preset_type == 'PARAMETRIC' else "Save source: Static Curve"
            status.label(text=label, icon='MODIFIER' if preset_type == 'PARAMETRIC' else 'CURVE_DATA')
        box.operator("cpc.save_user_profile", text="Save Profile Preset", icon='ADD')

        box.separator()
        category_row = box.row(align=True)
        category_row.prop(settings, "user_profile_category_filter", text="Category")
        category_row.operator("cpc.add_user_profile_category", text="", icon='ADD')
        manage = category_row.row(align=True)
        manage.enabled = user_profiles.category_filter_is_real(settings)
        manage.operator("cpc.rename_user_profile_category", text="Manage")

        box.prop(settings, "user_profile_search", text="Search", icon='VIEWZOOM')
        if str(getattr(settings, "user_profile_search", "") or "").strip():
            global_hint = box.row()
            global_hint.enabled = False
            global_hint.label(text="Global search • Category filter is temporarily ignored")

        box.prop(settings, "user_profile_selected", text="Preset")
        try:
            box.template_icon_view(settings, "user_profile_selected", show_labels=True, scale=5.0, scale_popup=5.0)
        except TypeError:
            box.template_icon_view(settings, "user_profile_selected", show_labels=True)

        count = box.row()
        count.enabled = False
        count.label(text=f"{user_profiles.visible_count()} of {user_profiles.total_count()} profiles")

        metadata = user_profiles.selected_metadata(settings)
        if metadata:
            info = box.row()
            info.enabled = False
            if metadata.get("profile_type") == 'PARAMETRIC':
                info.label(text="Editable CPC preset • recipe + geometry", icon='MODIFIER')
            else:
                info.label(text="Static Curve preset • geometry preserved", icon='CURVE_DATA')

            classification = box.row()
            classification.enabled = False
            category = metadata.get("category") or user_profiles.CATEGORY_UNCATEGORIZED_LABEL
            tags = metadata.get("tags", []) or []
            suffix = f" • {', '.join(tags[:3])}" if tags else ""
            classification.label(text=f"{category}{suffix}", icon='BOOKMARKS')

            if metadata.get("revision",1)>1 or metadata.get("derived_from"):
                revision = box.row()
                revision.enabled = False
                revision.label(text=f"Revision {metadata.get('revision',1)}"+(" • Derived preset" if metadata.get("derived_from") else ""))
            source_bits = [value for value in (metadata.get("source_collection"), metadata.get("source_reference")) if value]
            if source_bits:
                source_row = box.row()
                source_row.enabled = False
                source_row.label(text="Source: " + " • ".join(source_bits), icon='INFO')

        row = box.row(align=True)
        row.operator("cpc.load_user_profile", text="Load", icon='IMPORT')
        row.operator("cpc.edit_user_profile_info", text="Edit Info", icon='PREFERENCES')
        row.operator("cpc.refresh_user_profiles", text="Refresh", icon='FILE_REFRESH')
        row.operator("cpc.delete_user_profile", text="Delete", icon='TRASH')

        if _disclosure(box, settings, "show_user_profile_advanced", "Library Location"):
            advanced = box.box()
            advanced.prop(settings, "user_profile_library_path", text="Folder")
            hint = advanced.row()
            hint.enabled = False
            hint.label(text="Blank: default extension storage")

    def _draw_sweep(self, layout, context, settings):
        box=layout.box()
        box.label(text="Native Sweep",icon='MOD_CURVE')
        box.prop(settings,"active_profile",text="Profile")
        profile=settings.active_profile
        if profile:
            count=len(geometry.profile_users(profile))
            box.label(text=f"Shared profile • {count} bevel user(s)",icon='LINKED')
        obj=context.object
        current=geometry.sweep_profile(obj)
        if current:
            info=box.box()
            info.label(text=f"Selected Sweep • {obj.name}",icon='CURVE_DATA')
            info.label(text=f"Profile: {current.name} • {obj.data.dimensions}")
            if current!=profile:
                info.operator("cpc.use_sweep_profile",icon='EYEDROPPER')
            info.operator("cpc.make_sweep_profile_independent",icon='DUPLICATE')
            info.operator("cpc.reverse_sweep_path",icon='ARROW_LEFTRIGHT')
        adjust=box.box()
        target=current or profile
        adjust.label(text="Selected Sweep Profile Transform" if current else "Active Profile Transform",icon='ORIENTATION_LOCAL')
        adjust.enabled=bool(target)
        if target:
            adjust.label(text=f"{target.name} • {len(geometry.profile_users(target))} bevel user(s)")
            adjust.label(text="Changes affect all users of this profile")
            row=adjust.row(align=True)
            row.operator("cpc.flip_active_profile_x",text="Flip X").selected_sweep=bool(current)
            row.operator("cpc.flip_active_profile_y",text="Flip Y").selected_sweep=bool(current)
            row.operator("cpc.rotate_active_profile_90",text="Rotate 90°").selected_sweep=bool(current)
            row=adjust.row(align=True)
            row.prop(target,"cpc_placement_offset_x",text="Offset X")
            row.prop(target,"cpc_placement_offset_y",text="Offset Y")
            adjust.prop(target,"cpc_placement_scale",text="Uniform Scale")
            adjust.prop(target,"cpc_placement_rotation",text="Rotation")
        else:
            adjust.label(text="Choose a profile or select a CPC sweep")
        resolution=box.box()
        resolution.label(text="Cross-section Resolution")
        if target and any(s.type=='BEZIER' for s in target.data.splines):
            resolution.prop(target,"cpc_cross_section_resolution")
            resolution.prop(target,"cpc_cross_section_render_resolution")
            resolution.label(text="Shared by every sweep using this profile")
        elif target:
            resolution.label(text="Sampled profile: fixed vertex count")
        else:
            resolution.label(text="Select a Bézier profile or sweep")
        path=box.box()
        path.label(text="Path Settings")
        if current:
            path.operator("cpc.read_sweep_settings",text="Read Selected Settings",icon='IMPORT')
        path.prop(settings,"sweep_path_mode",text="Mode")
        path.prop(settings,"fill_caps",text="Fill Caps")
        if settings.sweep_path_mode!='2D':
            path.prop(settings,"twist_mode",text="Twist")
        path.prop(settings,"path_resolution",text="Resolution")
        row=path.row(align=True)
        row.prop(settings,"smooth_by_angle",text="Smooth by Angle")
        sub=row.row(align=True)
        sub.enabled=settings.smooth_by_angle
        sub.prop(settings,"smooth_angle",text="")
        if current:
            path.operator("cpc.apply_sweep_settings",icon='CHECKMARK')
        path.label(text="Settings apply on creation or explicit Apply")
        actions=box.column(align=True)
        if obj and obj.type=='MESH' and obj.mode=='EDIT':
            actions.operator("cpc.sweep_selected_edges",icon='OUTLINER_OB_CURVE')
        elif geometry.is_sweep_target(obj):
            actions.operator("cpc.apply_profile_to_curve",icon='MOD_CURVE')
            if current:
                actions.operator("cpc.convert_sweep_to_mesh",icon='OUTLINER_OB_MESH')
        else:
            actions.label(text="Select mesh edges or a separate path curve")

    def _draw_optimizer(self,layout,context,settings):
        box=layout.box()
        box.label(text="Optimize Profile",icon='MOD_DECIM')
        target=profile_optimizer.selected_profile(context)
        if not target:
            box.label(text="Select a committed profile or CPC sweep")
            return
        if target.get("cpc_optimized"):
            source=target.cpc_optimize_source
            box.label(text="Copy: "+target.name)
            box.label(text="Source: "+(source.name if source else "Missing"))
            box.label(text=f"Vertices: {sum(len(s.points) for s in target.data.splines)}")
            row=box.row()
            row.enabled=bool(source)
            row.operator("cpc.optimize_profile",text="Rebuild Optimized Copy",icon='FILE_REFRESH')
        elif target.type=='CURVE' and all(s.type=='BEZIER' for s in target.data.splines) and target.data.splines:
            box.label(text="Source: "+target.name)
            box.operator("cpc.optimize_profile",text="Create Optimized Copy",icon='DUPLICATE')
        else:
            box.label(text="Requires a committed Bézier source")
        box.label(text="Original geometry and links stay intact")
        box.label(text="Generated UVs: validate on the copy",icon='INFO')


_CLASSES = (CPC_OT_SelectPaletteComponent, CPC_OT_ManualEditComponent, CPC_PT_Main)


def register():
    component_palette.register()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    component_palette.unregister()
