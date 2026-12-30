import bpy
from bpy.types import Operator, Panel
from bpy.props import StringProperty

from . import architectural_components, architectural_recipes, compound_geometry, placement_parameters, primitives, user_profiles, viewport_overlay, semantic_paths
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


def _draw_edit_anchor(layout, obj):
    row = layout.row(align=True)
    row.label(text="Anchor")
    selected = int(obj.get("cpc_anchor_index", 0))
    for anchor, text in ((0, "Start"), (1, "End")):
        row.operator("cpc.set_edit_anchor", text=text, depress=selected == anchor).anchor = anchor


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
                hint.label(text="Semicircle: Depth = Chord / 2")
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
            info.label(text="G1 biarc • derived lobe")
        else:
            prop("bias", "Bias")
            row = layout.row(align=True)
            row.prop(owner, prefix + "concave_fullness", text="Concave")
            row.prop(owner, prefix + "convex_fullness", text="Convex")


def _draw_outer_extensions(layout,owner,prefix):
    box=layout.box()
    box.label(text="End Fillets")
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


def _draw_arch_params(layout, owner, component_id, prefix="arch_"):
    """Draw the curated packed public parameters for one Architectural Component."""
    def prop(name, text=None, **kwargs):
        layout.prop(owner, prefix + name, text=text or "", **kwargs)

    from .component_handles import KINDS
    if prefix=="cpc_arch_" and component_id in KINDS:
        handles=layout.row()
        handles.operator_context="INVOKE_DEFAULT"
        handles.operator("cpc.component_handles",text="Edit Handles",icon="CURVE_BEZCURVE")
    outer=component_id in semantic_paths.EXTENSION_IDS
    component_id=semantic_paths.WRAPPED.get(component_id,component_id)
    if component_id=="BEZIER_PROFILE":
        prop("width","Chord")
        for side in ("start","end"):
            row=layout.row(align=True)
            row.prop(owner,prefix+"bezier_"+side+"_x",text=side.title()+" X")
            row.prop(owner,prefix+"bezier_"+side+"_y",text="Y")
        if prefix=="cpc_arch_":
            layout.operator("cpc.edit_bezier_handles",text="Edit Handles",icon="CURVE_BEZCURVE")
        return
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
        else:
            for side in ("start","end"):
                if mode in {"BOTH",side.upper()}:
                    row=layout.row(align=True)
                    row.prop(owner,prefix+"quirk_"+side+"_width",text=side.title()+" Width")
                    row.prop(owner,prefix+"quirk_"+side+"_depth",text="Depth")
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

    if component_id == 'V_GROOVE':
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Width")
        row.prop(owner, prefix + "height", text="Depth")

    if component_id == 'REBATE':
        row = layout.row(align=True)
        row.prop(owner, prefix + "width", text="Width")
        row.prop(owner, prefix + "height", text="Depth")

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
            info.label(text="G1 biarc • derived lobe")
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
        directions.label(text="Local Directions")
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
            hint.label(text="Half-round: Depth = Chord / 2")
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
                layout.label(text=f"Radius ratio: {solution.radius_ratio:.2f} : 1")
            except Exception:
                pass
            if getattr(owner, prefix+"arc_construction_mode") == 'FULLNESS':
                row = layout.row(align=True)
                row.prop(owner, prefix+"fullness", text="Upper Fullness")
                row.prop(owner, prefix+"secondary_fullness", text="Lower Fullness")
            else:
                layout.label(text="G1 quarter-circle join")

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
        _draw_edit_anchor(layout, obj)
        layout.prop(context.scene.cpc_settings,"maintain_connected_parts",text="Keep Connections")

    def execute(self, context):
        return {'FINISHED'}


_picker_handles = []


class CPC_OT_PresetNames(Operator):
    """Choose a preset by name. Scroll or use the arrow keys and Enter"""
    bl_idname = "cpc.preset_names"
    bl_label = "Choose Preset"
    bl_options = {'INTERNAL', 'BLOCKING'}

    def invoke(self, context, event):
        settings = context.scene.cpc_settings
        # Keep identifiers, never enum indices, across filter changes.
        self._presets = [(key, name) for key, name, *_ in user_profiles.enum_items(settings, context)
                      if key != "__NONE__"]
        region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
        if not self._presets or not region:
            return {'CANCELLED'}
        self.area, self.region = context.area, region
        self.index = next((i for i, (key, _) in enumerate(self._presets)
                           if key == settings.user_profile_selected), 0)
        self.scale = scale = viewport_overlay._ui_scale(context)
        self.pitch = 32 * scale
        with context.temp_override(region=region):
            left, self.right, margin = viewport_overlay._hud_available(context)
        self.left = max(left, self.right - 520*scale)
        self.detail_width = 184*scale if self.right-self.left >= 365*scale else 0.
        self._sizes = {}
        self.rows = min(12, len(self._presets), int((region.height-2*margin)/self.pitch))
        if self.rows < 1 or self.right-self.left < 80*scale:
            self.report({'INFO'}, "Use the thumbnail browser or widen the viewport")
            return {'CANCELLED'}
        self.top = min(region.height-margin, max(event.mouse_y-region.y+self.pitch/2,
                                                margin+self.pitch*self.rows))
        self.first = min(len(self._presets)-self.rows, max(0,self.index-self.rows//2))
        self.handler = bpy.types.SpaceView3D.draw_handler_add(self.draw_names, (), 'WINDOW', 'POST_PIXEL')
        _picker_handles.append(self.handler)
        context.window_manager.modal_handler_add(self)
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}

    def draw_names(self):
        if bpy.context.region != self.region:
            return
        import blf
        rect = viewport_overlay._rectangle
        detail = self.detail_width if self.top >= 5*self.pitch else 0.
        edge = self.right-detail
        bottom = self.top-self.rows*self.pitch
        rect(self.left, bottom, self.right, self.top, (.035,.04,.05,1.))
        viewport_overlay._font_setup(0, 17*self.scale)
        try:
            if detail:
                from . import dimension_tools
                key = self._presets[self.index][0]
                if key not in self._sizes:
                    settings = bpy.context.scene.cpc_settings
                    meta = user_profiles.metadata_for_identifier(settings, key)
                    dims = meta.get("dimensions") if meta else None
                    self._sizes[key] = dimension_tools.library_size(bpy.context, dims) if dims else None
                if self._sizes[key]:
                    rect(edge, min(bottom,self.top-4*self.pitch), self.right, self.top, (.055,.065,.08,1.))
                    for j, (label, value) in enumerate(zip(("Width","Height"),self._sizes[key])):
                        y = self.top-(2*j+.75)*self.pitch
                        blf.size(0,14*self.scale)
                        blf.color(0,.74,.8,.87,1.)
                        blf.position(0,edge+14*self.scale,y,0)
                        blf.draw(0,label)
                        blf.size(0,21*self.scale)
                        w = blf.dimensions(0,value)[0]
                        if w > detail-26*self.scale:
                            blf.size(0,21*self.scale*(detail-26*self.scale)/w)
                        blf.color(0,1.,1.,1.,1.)
                        blf.position(0,edge+14*self.scale,y-self.pitch,0)
                        blf.draw(0,value)
            blf.size(0,17*self.scale)
            for i in range(self.first, self.first+self.rows):
                y = self.top-(i+1-self.first)*self.pitch
                if i == self.index:
                    rect(self.left+2,y+1,edge-2,y+self.pitch-1,(.05,.22,.37,1.))
                text = self._presets[i][1][:128]
                while text and blf.dimensions(0,text)[0] > edge-self.left-24*self.scale:
                    text = text[:-2]+'…' if len(text)>1 else ''
                w = blf.dimensions(0,text)[0]
                blf.color(0,.97,.97,.97,1.)
                blf.position(0,(self.left+edge-w)/2,y+.31*self.pitch,0)
                blf.draw(0,text)
            if self.rows < len(self._presets):
                unit = self.rows*self.pitch/len(self._presets)
                rect(edge-4*self.scale, self.top-(self.first+self.rows)*unit,
                     edge, self.top-self.first*unit, (.42,.55,.68,1.))
        finally:
            viewport_overlay._font_teardown(0)

    def cancel(self, context):
        if self.handler in _picker_handles:
            bpy.types.SpaceView3D.draw_handler_remove(self.handler, 'WINDOW')
            _picker_handles.remove(self.handler)
        if context.area:
            context.area.tag_redraw()

    def modal(self, context, event):
        key = event.type
        if context.area != self.area or key in {'ESC','RIGHTMOUSE','WINDOW_DEACTIVATE'}:
            self.cancel(context)
            return {'CANCELLED'}
        x, y = event.mouse_x-self.region.x, event.mouse_y-self.region.y
        row = int((self.top-y)//self.pitch)
        edge = self.right - (self.detail_width if self.top >= 5*self.pitch else 0.)
        inside = self.left <= x <= edge and 0 <= row < self.rows
        if key == 'MOUSEMOVE' and inside:
            self.index = self.first+row
        if event.value == 'PRESS':
            if key in {'LEFTMOUSE','RET','NUMPAD_ENTER'}:
                self.cancel(context)
                if key == 'LEFTMOUSE' and not inside:
                    return {'CANCELLED'}
                index = self.first+row if key == 'LEFTMOUSE' else self.index
                identifier = self._presets[index][0]
                settings = context.scene.cpc_settings
                if any(item[0]==identifier for item in user_profiles.enum_items(settings,context)):
                    settings.user_profile_selected = identifier
                    return {'FINISHED'}
                return {'CANCELLED'}
            if key in {'WHEELUPMOUSE','WHEELDOWNMOUSE'}:
                step = -1 if key=='WHEELUPMOUSE' else 1
                self.first = min(len(self._presets)-self.rows,max(0,self.first+step))
                self.index = self.first+(row if inside else 0)
            elif key in {'UP_ARROW','DOWN_ARROW'}:
                self.index = min(len(self._presets)-1,max(0,self.index+(-1 if key=='UP_ARROW' else 1)))
                self.first = max(self.index-self.rows+1,min(self.first,self.index))
        self.area.tag_redraw()
        return {'RUNNING_MODAL'}


def _library_icon_scale(sidebar_width):
    """Use the thumbnail column up to the native preview resolution."""
    return min(16., max(1., (sidebar_width - 44.) * .60 / 16.))


def _library_detail_layout(size, count):
    # Share the icon's vertical budget across two dimensions and 1–3 details.
    # A small inset keeps the text inside the thumbnail edges at narrow widths.
    height = .90 * size * (16. / 20.)
    line = min(1.15, height / count)
    return line, max(0., (height - count*line) / 2.)


class CPC_PT_Main(Panel):
    bl_label = "Curve Profile Creator"
    bl_idname = "CPC_PT_main"
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = "Profile"

    def draw(self, context):
        layout = self.layout
        settings = context.scene.cpc_settings
        from . import assembly_editor
        if assembly_editor.session and assembly_editor.session.area==context.area:
            assembly_editor.panel(layout,context)
            return
        row = layout.row(align=True)
        row.label(text=f"v{EXTENSION_VERSION}", icon='INFO')
        row.prop(settings, "viewport_guides", text="", icon='OVERLAY', toggle=True)
        row.prop(settings, "measure_dimensions", text="", icon='DRIVER_DISTANCE', toggle=True)
        if settings.measure_dimensions:
            row=layout.row(align=True)
            row.prop(settings,"measure_units",text="")
            options=layout.row(align=True)
            options.prop(settings,"measure_show_size",text="W / H",toggle=True)
            options.prop(settings,"measure_show_junctions",text="Junctions",toggle=True)
            if settings.measure_show_junctions:
                layout.row(align=True).prop(settings,"measure_angle_mode",expand=True)
            if settings.measure_units in {'ARCH','FRACTION'}:
                row=layout.row(align=True)
                row.prop(settings,"measure_fraction_mode",text="")
                row.prop(settings,"measure_denominator",text="Den")

        addon = context.preferences.addons.get(__package__)
        owner = addon.preferences if addon and hasattr(addon.preferences, "ui_tab") else settings
        layout.prop(owner, "ui_tab", expand=True)
        if owner.ui_tab not in {'ASSEMBLY', 'LIBRARY', 'SWEEP'}:
            selected = _selected_cpc_part(context)
            if selected and selected.get("cpc_parametric"):
                row = layout.row(align=True)
                if viewport_overlay.dimension_edit_active():
                    row.operator("cpc.viewport_dimension_edit",text="Exit Edit (E)",icon='CANCEL')
                else:
                    row.operator("cpc.manual_edit_component",text="Manual Edit",icon='PREFERENCES')
                    from .component_handles import KINDS, CYMA, ROUND, NOSE
                    kind=selected.get("cpc_arch_component_id")
                    if kind in KINDS:
                        row.operator_context='INVOKE_DEFAULT'
                        label="Curve Options" if kind in CYMA|ROUND|{NOSE,'SCOTIA_PROFILE'} else "Edit Handles"
                        row.operator("cpc.component_handles",text=label,icon='CURVE_BEZCURVE')
            self._draw_construction(layout, context, settings)
            self._draw_build(layout, context, settings)
        elif owner.ui_tab == 'ASSEMBLY':
            assembly_editor.panel(layout,context)
        elif owner.ui_tab == 'LIBRARY':
            self._draw_user_profiles(layout, context, settings)
        else:
            self._draw_sweep(layout, context, settings)
            if context.mode!="EDIT_MESH":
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
                     text="Repeat Tangent"+(f" ({label})" if label else ""),icon='DUPLICATE')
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
            'QUIRK_BEAD': "Quirk Bead", 'STEP_PROFILE': "Step", 'BEZIER_PROFILE': "Bézier",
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
        box.operator("cpc.draw_profile", text="Draw", icon='CURVE_BEZCURVE')
        # Keep the existing native workflow until the new Draw tool is validated.
        row = box.row(align=True)
        row.operator("cpc.add_custom_bezier", text="Add Bézier", icon='CURVE_BEZCURVE')
        row.operator("cpc.adopt_bezier_part", text="Adopt Bézier", icon='OUTLINER_OB_CURVE')

        selected = component_palette.entry(part)
        box.label(text=selected[2] if selected else part)
        params = box.column(align=True)
        if settings.construction_kind in {'ARCH', 'CONSTRUCTED'}:
            _draw_arch_params(params, settings, part, prefix="arch_")
            box.operator("cpc.place_architectural_component", text="Place", icon='ADD')
        else:
            _draw_primitive_params(params, settings, part, prefix="parametric_")
            box.operator("cpc.place_part", text="Place", icon='ADD')

        box.prop(settings,"handle_stage")
        snap = box.column(align=True)
        snap.label(text="Snap", icon='SNAP_ON')
        row = snap.row(align=True)
        row.prop(settings, "snap_axes", text="Axes", toggle=True)
        row.prop(settings, "snap_grid", text="Grid", toggle=True)
        row.prop(settings, "snap_endpoints", text="End", toggle=True)
        row.prop(settings, "snap_tangents", text="Tan", toggle=True)
        row.prop(settings, "snap_midpoints", text="Mid", toggle=True)
        if settings.snap_grid:
            snap.prop(settings, "snap_grid_spacing", text="Spacing")
            snap.prop(settings, "snap_divisions", text="Divisions")
        if _disclosure(box, settings, "show_placement_advanced", "Placement Settings"):
            advanced = box.box()
            row = advanced.row(align=True)
            row.prop(settings, "snap_pixels", text="Snap Radius")
            row.prop(settings, "rotation_snap_degrees", text="Rotation Snap°")
            advanced.label(text="End → Tan → Mid → Grid")
            advanced.label(text="Tab Anchor • X/Y Flip • R Rotate")
            advanced.label(text="Wheel Size • A Align")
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
            # Separate short key groups rather than a single clipped label.
            shortcut_text = placement_parameters.shortcut_text(param_map)
            if shortcut_text:
                for group in shortcut_text.split(" • "):
                    advanced.label(text=group)
            if settings.construction_kind in {'ARCH', 'CONSTRUCTED'} and component_id in architectural_recipes.DIRECTIONAL_COMPONENTS:
                advanced.label(text="G/B Direction • Shift Reverse")
                advanced.label(text="F/J: Length → Angle")
                if component_id in semantic_paths.EXTENSION_IDS:
                    advanced.label(text="U/I Enable • Q Equal")
            advanced.label(text="Enter Accept • Esc Cancel")

    def _draw_selected_part(self, box, context, settings, selected):
        if selected.get("cpc_custom_bezier"):
            selected_box = box.box()
            selected_box.label(text="Custom Bézier", icon='OUTLINER_OB_CURVE')
            selected_box.label(text="Tab: Edit Points")
            _draw_edit_anchor(selected_box, selected)
            return

        primitive_id = str(selected.get("cpc_primitive_id", "LINE"))
        primitive_name = str(selected.get("cpc_primitive_name", primitive_id))
        role = str(selected.get("cpc_role", "") or "").replace('_', ' ').title()
        arch_controller = architectural_components.controller_for(selected) if selected.get("cpc_arch_instance_id") else None

        selected_box = box.box()
        if arch_controller:
            group_parts = architectural_components.instance_parts(arch_controller)
            index = int(selected.get("cpc_arch_part_index", 0)) + 1
            name = str(arch_controller.get("cpc_arch_component_name", "") or primitive_name)
            selected_box.label(text=name, icon='ORIENTATION_LOCAL')
            if len(group_parts) > 1:
                selected_box.label(text=f"{role or primitive_name} • {index}/{len(group_parts)}")
        else:
            selected_box.label(text=primitive_name, icon='ORIENTATION_LOCAL')
            _draw_primitive_params(selected_box, selected, primitive_id, prefix="cpc_param_")

        # One interaction surface for semantic viewport dimensions + units.
        row = selected_box.row(align=True)
        if viewport_overlay.dimension_edit_active():
            row.operator("cpc.viewport_dimension_edit", text="Exit Edit (E)", icon='CHECKMARK')
        else:
            row.operator("cpc.viewport_dimension_edit", text="Edit (E)", icon='EDITMODE_HLT')
        row.prop(settings, "viewport_unit_mode", text="")
        if settings.viewport_unit_mode == 'ARCH':
            row.prop(settings, "imperial_fraction_denominator", text="")

        # Universal CPC edit-anchor + rotation surface. The chosen endpoint stays
        # fixed for semantic dimensions and CPC Part Rotation; the opposite
        # endpoint-junction side follows.
        _draw_edit_anchor(selected_box, selected)

        gesture_row = selected_box.row(align=True)
        gesture_row.operator("cpc.component_rotate", text="Rotate (R)")
        gesture_row.operator("cpc.component_resize", text="Size (S)")
        selected_box.prop(selected, "cpc_part_rotation", text="Rotation")
        snap = float(settings.rotation_snap_degrees)
        row = selected_box.row(align=True)
        op = row.operator("cpc.adjust_part_rotation", text=f"−{snap:g}°")
        op.action = 'NEGATIVE'
        op = row.operator("cpc.adjust_part_rotation", text="Reset")
        op.action = 'RESET'
        op = row.operator("cpc.adjust_part_rotation", text=f"+{snap:g}°")
        op.action = 'POSITIVE'

        connected_count = primitives.connected_moving_side_count(selected)
        if connected_count:
            selected_box.label(text=f"{connected_count} connected on moving side", icon='LINKED')

        if arch_controller:
            component_id = str(arch_controller.get("cpc_arch_component_id", ""))
            if _disclosure(selected_box, settings, "show_arch_component_parameters", "Parameters"):
                packed = selected_box.box()
                _draw_arch_params(packed, arch_controller, component_id, prefix="cpc_arch_")

    def _draw_build(self, layout, context, settings):
        box = layout.box()
        box.label(text="Profile", icon='MOD_CURVE')

        selected = _selected_cpc_part(context)
        if selected:
            self._draw_selected_part(box, context, settings, selected)
            assembly = box.box()
            assembly.label(text="Assembly", icon='MOD_MIRROR')
            assembly.operator("cpc.component_assembly", text="Duplicate", icon='DUPLICATE').action = 'DUPLICATE'
            row = assembly.row(align=True)
            row.operator("cpc.component_assembly", text="Flip X").action = 'FLIP_X'
            row.operator("cpc.component_assembly", text="Flip Y").action = 'FLIP_Y'
            row = assembly.row(align=True)
            row.operator("cpc.component_assembly", text="Mirror X").action = 'MIRROR_X'
            row.operator("cpc.component_assembly", text="Mirror Y").action = 'MIRROR_Y'
            assembly.prop(settings, "maintain_connected_parts", text="Keep Connections")
            row = assembly.row(align=True)
            row.operator("cpc.component_assembly", text="Detach").action = 'DETACH'
            row.operator("cpc.reconnect_touching_endpoints", text="Reconnect", icon='AUTOMERGE_ON')
        else:
            info = box.row()
            info.enabled = False
            info.label(text="Select a component")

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
            row.operator("cpc.commit_profile", text="Recommit", icon='CHECKMARK')
            row.operator("cpc.cancel_profile_edit", text="Cancel", icon='CANCEL')
        else:
            box.operator("cpc.commit_profile", text="Commit", icon='CHECKMARK')
            profile = settings.active_profile
            if profile and profile.get("cpc_recipe_json"):
                box.operator("cpc.reopen_profile", text="Edit Profile", icon='OUTLINER_OB_CURVE')

        if _disclosure(box, settings, "show_commit_advanced", "Utilities"):
            advanced = box.box()
            advanced.prop(settings, "preserve_bezier", text="Preserve Bézier")
            row = advanced.row(align=True)
            if settings.preserve_bezier:
                row.prop(settings, "merge_tolerance", text="Merge")
            else:
                row.prop(settings, "sample_resolution", text="Resolution")
                row.prop(settings, "merge_tolerance", text="Merge")
            row = advanced.row(align=True)
            row.operator("cpc.show_parts", text="Show Parts", icon='HIDE_OFF')
            row.operator("cpc.use_selected_profile", text="Use Selected", icon='EYEDROPPER')
            if not selected:
                advanced.operator("cpc.reconnect_touching_endpoints", text="Reconnect", icon='AUTOMERGE_ON')

    def _draw_user_profiles(self, layout, context, settings):
        box = layout.box()
        box.prop(settings,"library_kind",expand=True)

        source = context.object if context.object and context.object.type == 'CURVE' and not context.object.get("cpc_part") else settings.active_profile
        if source and source.get("cpc_assembly_json") and settings.library_kind=="PROFILE":
            source=None
        if source and not source.get("cpc_assembly_json") and settings.library_kind=="ASSEMBLY":
            source=None
        if source and source.get("cpc_assembly_json"):
            box.operator("cpc.save_assembly",text="Save Assembly",icon='ADD')
        elif source:
            preset_type, reason = user_profiles.profile_type_for_save(source)
            status = box.row()
            status.enabled = False
            label = "Save: Editable CPC" if preset_type == 'PARAMETRIC' else "Save: Static Curve"
            status.label(text=label, icon='MODIFIER' if preset_type == 'PARAMETRIC' else 'CURVE_DATA')
            box.operator("cpc.save_user_profile", text="Save Preset", icon='ADD')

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
            global_hint.label(text="Search: all categories")

        metadata = user_profiles.selected_metadata(settings)
        title = box.row()
        title.scale_y = 1.4
        title.enabled = bool(metadata)
        title.operator_context = 'INVOKE_DEFAULT'
        title.operator("cpc.preset_names", text=(metadata["name"]+"    ▾") if metadata else "No matching presets")
        if metadata:
            from . import dimension_tools
            # Allocate the larger share of the visible card to the clickable
            # thumbnail. Keep the gallery tile size independent of the sidebar.
            available = context.region.width / viewport_overlay._ui_scale(context)
            size = _library_icon_scale(available)
            preview = box.split(factor=.60, align=False)
            icon = preview.column().row(align=True)
            icon.alignment = 'CENTER'
            icon.template_icon_view(settings, "user_profile_selected", show_labels=True,
                                    scale=size, scale_popup=8.0)
            dims = metadata.get("dimensions")
            if dims:
                info = preview.column(align=True)
                width, height = dimension_tools.library_size(context, dims)
                lines = ("W  " + width, "H  " + height, *dims["details"])
                line_height, inset = _library_detail_layout(size, len(lines))
                # An empty label has a predictable height in Blender UI units.
                if inset > .01:
                    pad = info.row()
                    pad.scale_y = inset
                    pad.label(text="")
                for text in lines:
                    row = info.row()
                    row.scale_y = line_height
                    row.label(text=text)

        count = box.row(align=True)
        count.label(text=f"{user_profiles.visible_count()} of {user_profiles.total_count()} presets")
        if metadata:
            icon = {"PARAMETRIC":"CHECKMARK", "ASSEMBLY":"GROUP"}.get(metadata["profile_type"], "CURVE_DATA")
            count.label(text="", icon=icon)

        row = box.row(align=True)
        row.operator("cpc.load_user_profile", text="Load", icon='IMPORT')
        row.operator("cpc.edit_user_profile_info", text="Edit Info", icon='PREFERENCES')
        row.operator("cpc.refresh_user_profiles", text="Refresh", icon='FILE_REFRESH')
        row.operator("cpc.delete_user_profile", text="Delete", icon='TRASH')

    def _draw_sweep(self, layout, context, settings):
        box=layout.box()
        from . import edge_sets
        box.prop(settings,"active_profile",text="Profile / Assembly")
        edge_sets.draw(box,context)
        profile=settings.active_profile
        obj=context.object
        current=geometry.sweep_profile(obj)
        if current:
            info=box.box()
            info.label(text=obj.name,icon='CURVE_DATA')
            info.label(text=f"{current.name} • {obj.data.dimensions}")
            if current!=profile:
                info.operator("cpc.use_sweep_profile",text="Use as Active",icon='EYEDROPPER')
            info.operator("cpc.make_sweep_profile_independent",text="Make Independent",icon='DUPLICATE')
            info.operator_context='INVOKE_DEFAULT'
            info.operator("cpc.fix_miters",text="Straighten + Miter",icon='MOD_BEVEL')
            info.operator("cpc.reverse_sweep_path",text="Reverse Path",icon='ARROW_LEFTRIGHT')
        adjust=box.box()
        target=current or profile
        adjust.label(text="Sweep Profile Transform" if current else "Profile Transform",icon='ORIENTATION_LOCAL')
        adjust.enabled=bool(target)
        if target:
            users = len(geometry.profile_users(target))
            if users > 1:
                adjust.label(text=f"Shared edits • {users} sweeps", icon='LINKED')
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
            adjust.label(text="Select a profile or sweep")
        resolution=box.box()
        resolution.label(text="Profile Resolution")
        if target and any(s.type=='BEZIER' for s in target.data.splines):
            resolution.prop(target,"cpc_cross_section_resolution")
            resolution.prop(target,"cpc_cross_section_render_resolution")
        elif target:
            resolution.label(text="Sampled: fixed vertices")
        else:
            resolution.label(text="Select a Bézier profile")
        path=box.box()
        path.label(text="Path")
        if current:
            path.operator("cpc.read_sweep_settings",text="Read Settings",icon='IMPORT')
        path.prop(settings,"sweep_path_mode",text="Mode")
        path.prop(settings,"fill_caps",text="Fill Caps")
        if settings.fill_caps and target and target.get("cpc_assembly_json"):
            path.label(text="Check touching or nested caps",icon='ERROR')
        if settings.sweep_path_mode!='2D': 
            path.prop(settings,"twist_mode",text="Twist")
        path.prop(settings,"path_resolution",text="Resolution")
        row=path.row(align=True)
        row.prop(settings,"smooth_by_angle",text="Smooth by Angle")
        sub=row.row(align=True)
        sub.enabled=settings.smooth_by_angle
        sub.prop(settings,"smooth_angle",text="")
        if current:
            path.operator("cpc.apply_sweep_settings",text="Apply Settings",icon='CHECKMARK')
        actions=box.column(align=True)
        if obj and obj.type=='MESH':
            return
        if geometry.is_sweep_target(obj):
            actions.operator("cpc.apply_profile_to_curve",icon='MOD_CURVE')
            if current:
                actions.operator("cpc.convert_sweep_to_mesh",icon='OUTLINER_OB_MESH')
        else:
            actions.label(text="Select edges or a path curve")

    def _draw_optimizer(self,layout,context,settings):
        box=layout.box()
        box.label(text="Optimize",icon='MOD_DECIM')
        target=profile_optimizer.selected_profile(context)
        if not target:
            box.label(text="Select a profile or sweep")
            return
        if target.get("cpc_assembly_json"):
            box.label(text="Assembly optimization unavailable")
            return
        if target.get("cpc_optimized"):
            source=target.cpc_optimize_source
            box.label(text="Copy: "+target.name)
            box.label(text="Source: "+(source.name if source else "Missing"))
            box.label(text=f"Vertices: {sum(len(s.points) for s in target.data.splines)}")
            row=box.row()
            row.enabled=bool(source)
            row.operator("cpc.optimize_profile",text="Rebuild Copy",icon='FILE_REFRESH')
        elif target.type=='CURVE' and all(s.type=='BEZIER' for s in target.data.splines) and target.data.splines:
            box.label(text="Source: "+target.name)
            box.operator("cpc.optimize_profile",text="Create Copy",icon='DUPLICATE')
        else:
            box.label(text="Requires a committed Bézier source")
        box.label(text="Original unchanged • check copy UVs",icon='INFO')


_CLASSES = (CPC_OT_SelectPaletteComponent, CPC_OT_ManualEditComponent, CPC_OT_PresetNames, CPC_PT_Main)


def register():
    component_palette.register()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)


def unregister():
    while _picker_handles:
        bpy.types.SpaceView3D.draw_handler_remove(_picker_handles.pop(), "WINDOW")
    for cls in reversed(_CLASSES):
        bpy.utils.unregister_class(cls)
    component_palette.unregister()
