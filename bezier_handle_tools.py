"""Direct XY handle editing of the two-endpoint parametric Bézier component."""
import math

import bpy
from bpy_extras import view3d_utils
from mathutils import Vector

from . import architectural_components as arch, geometry, viewport_overlay, primitives

KIND = "BEZIER_PROFILE"
OWNER = "BEZIER_HANDLES"


def target(obj):
    if (obj and obj.type == 'CURVE' and not obj.get("cpc_preview")
            and obj.get("cpc_arch_component_id") == KIND
            and obj.get("cpc_arch_controller")
            and (obj.get("cpc_build_session_id") or obj.get("cpc_owner_profile_id"))):
        spline = obj.data.splines[0] if len(obj.data.splines) == 1 else None
        if spline and spline.type == 'BEZIER' and len(spline.bezier_points) == 2:
            return obj
    return None


def handle_guides(obj):
    """Only the two actual cubic control handles, not the unused outer pair."""
    points = obj.data.splines[0].bezier_points
    a, b = points[0], points[1]
    m = obj.matrix_world
    start, end = m @ a.co, m @ b.co
    return [(start, start, m @ a.handle_right), (m @ b.handle_left, end, end)]


def set_handle_offset(obj, side, xy, context=None):
    obj = target(obj)
    if obj is None or side not in {"start", "end"}:
        raise ValueError("Select a placed Bézier Profile and a valid handle")
    x, y = map(float, xy)
    if not math.isfinite(x) or not math.isfinite(y):
        raise ValueError("Handle coordinates must be finite")
    p = arch.controller_parameters(obj)
    p["bezier_"+side+"_x"], p["bezier_"+side+"_y"] = x, y
    return arch.apply_parameters(obj, p, context)


def local_mouse(region, rv3d, matrix, xy):
    """Project into the component plane even after flipping or rotation."""
    inverse = matrix.inverted_safe()
    ray = view3d_utils.region_2d_to_vector_3d(region, rv3d, xy)
    origin = view3d_utils.region_2d_to_origin_3d(region, rv3d, xy)
    local_origin = inverse @ origin
    direction = inverse.to_3x3() @ ray
    if abs(direction.z) < 1e-9:
        return None
    hit = local_origin - direction * (local_origin.z / direction.z)
    return Vector((hit.x, hit.y))


class CPC_OT_EditBezierHandles(bpy.types.Operator):
    bl_idname = "cpc.edit_bezier_handles"
    bl_label = "CPC: Edit Bézier Handles"
    bl_description = "Drag either handle in the component plane; Enter accepts, Esc restores"
    bl_options = {'REGISTER', 'UNDO', 'BLOCKING'}

    @classmethod
    def poll(cls, context):
        obj=target(context.active_object)
        if context.mode != 'OBJECT' or obj is None or viewport_overlay.interaction_active():
            return False
        from .operators import _active_builder_parts
        return obj in _active_builder_parts(context.scene,context.scene.cpc_settings)

    def _refresh(self, context):
        guides = handle_guides(self.obj)
        viewport_overlay.update_modal(owner=OWNER, preview_handles=guides,
            active_field=(self.side or self.preferred).title(),
            preview_chains=geometry.sample_curve_object_world(self.obj, resolution=primitives.BEZIER_PROFILE_RESOLUTION),
            lines=["Drag handles • Shift Fine", "R Rotate • S Scale", "1/2 Choose overlapping handle", "Enter Confirm • Esc Cancel"])

    def invoke(self, context, event):
        if not context.area or context.area.type != 'VIEW_3D':
            self.report({'WARNING'}, "Use Edit Handles in the 3D Viewport")
            return {'CANCELLED'}
        self.region = next((r for r in context.area.regions if r.type == 'WINDOW'), None)
        self.rv3d = context.space_data.region_3d
        if not self.region or not self.rv3d:
            return {'CANCELLED'}
        self.obj = target(context.active_object)
        if self.obj is None:
            return {'CANCELLED'}
        self.original = arch.controller_parameters(self.obj)
        self.initial_rotation = self.obj.cpc_part_rotation
        self.transform_key = None
        self.side = None
        self.preferred = "start"
        self.last_mouse = None
        viewport_overlay.begin_modal(OWNER, title="Bézier Profile", mode="HANDLE EDIT",
            area_ptr=context.area.as_pointer(), region_ptr=self.region.as_pointer())
        self._refresh(context)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context, restore):
        try:
            if restore and target(self.obj) is not None:
                self.obj.cpc_part_rotation=self.initial_rotation
                arch.apply_parameters(self.obj, self.original, context)
        except ReferenceError:
            pass
        finally:
            viewport_overlay.clear_modal(OWNER)
        return {'CANCELLED'} if restore else {'FINISHED'}

    def cancel(self, context):
        self._finish(context, True)

    def modal(self, context, event):
        try:
            if target(self.obj) is None:
                return self._finish(context, False)
        except ReferenceError:
            viewport_overlay.clear_modal(OWNER)
            return {'CANCELLED'}
        if event.type in {'ESC', 'RIGHTMOUSE'} and event.value == 'PRESS':
            return self._finish(context, True)
        if event.type in {'RET','NUMPAD_ENTER'} and event.value == 'PRESS':
            return self._finish(context, False)
        return handle_event(self, context, event)

    def parameters(self):
        return arch.controller_parameters(self.obj)

    def apply_offset(self, context):
        set_handle_offset(self.obj,self.side,self.offset,context)


class PlacementHandles:
    """Temporary interaction state. Only the placement operator can publish a part."""
    def __init__(self, op, region, rv3d):
        self.op, self.region, self.rv3d = op, region, rv3d
        self.obj = op._parts[0]
        self.side = self.last_mouse = None
        self.preferred = "start"

    def parameters(self):
        return self.op._arch_params

    def apply_offset(self, context):
        op = self.op
        prefix = "bezier_"+self.side+"_"
        op._arch_params[prefix+"x"], op._arch_params[prefix+"y"] = self.offset
        # Only touch the free control during mouse movement. Rebuild the
        # semantic metadata and proxy once when accepting the placement.
        a, b = self.obj.data.splines[0].bezier_points
        offset = self.offset.to_3d()
        if self.side == "start":
            a.handle_right = a.co + offset
        else:
            b.handle_left = b.co + offset
        self.obj.data.update_tag()

    def accept(self):
        op = self.op
        # Refresh resets local transforms. Keep the snapped chord fixed even
        # when a changed tangent would normally trigger automatic alignment.
        frame = self.obj.matrix_world.copy()
        op._local_matrices = arch.refresh_preview(op._obj, op._parts, KIND, op._arch_params)
        self.obj.matrix_world = frame

    def _refresh(self, context):
        from .operators import _sync_placement_overlay
        _sync_placement_overlay(self.op, context)

    def report(self, level, message):
        self.op.report(level, message)

    def _finish(self, context, restore):
        self.op._handle_stage = None
        self.op._cleanup(context)
        return {'CANCELLED'}


def handle_event(self, context, event):
    """Shared picking and incremental local-plane dragging for both editors."""
    xy = Vector((event.mouse_x-self.region.x, event.mouse_y-self.region.y))
    if self.side is None and event.type in {'R','S'} and event.value=='PRESS':
        from .component_handles import rotation_value
        self.transform_key='Rotate' if event.type=='R' else 'Scale'
        self.transform_base=dict(self.parameters())
        self.transform_angle=rotation_value(self.obj,getattr(self,'op',None))
        self.transform_x=xy.x
        self.transform_pixels=0.
        viewport_overlay.update_modal(active_field=self.transform_key+' • Move horizontally')
        return {'RUNNING_MODAL'}
    if getattr(self,'transform_key',None):
        if event.type=='LEFTMOUSE' and event.value=='PRESS':
            self.transform_key=None
            self._refresh(context)
        elif event.type=='MOUSEMOVE':
            from .component_handles import rotate_to, transform_amount, recipes
            op=getattr(self,'op',None)
            anchor=op.anchor_index if op else int(self.obj.get('cpc_anchor_index',0))
            self.transform_pixels+=(xy.x-self.transform_x)*(.1 if event.shift else 1.)
            self.transform_x=xy.x
            amount=transform_amount(context,self.transform_key,self.transform_pixels/viewport_overlay._ui_scale(context),event)
            if self.transform_key=='Rotate':
                rotate_to(self.obj,op,anchor,self.transform_angle+amount)
                label=f'Rotate  {math.degrees(amount):.1f}°'
            else:
                p=recipes.scale_length_parameters(KIND,self.transform_base,amount)
                if op:
                    op._arch_params=p
                    start,end=self.obj.data.splines[0].bezier_points
                    frame=self.obj.matrix_world.copy()
                    fixed=frame @ (end if anchor else start).co
                    end.co=(p['width'],0,0)
                    for side,pt,attr in [('start',start,'handle_right'),('end',end,'handle_left')]:
                        prefix='bezier_'+side+'_'
                        setattr(pt,attr,pt.co+Vector((p[prefix+'x'],p[prefix+'y'],0)))
                    frame.translation+=fixed-frame @ (end if anchor else start).co
                    self.obj.matrix_world=frame
                    self.obj.data.update_tag()
                else:
                    arch.apply_parameters(self.obj,p,context)
                label=f'Scale  {amount:.3f}×'
            self._refresh(context)
            viewport_overlay.update_modal(active_field=label)
        return {'RUNNING_MODAL'}
    if event.type in {'ONE','TWO'} and event.value == 'PRESS' and self.side is None:
        self.preferred="start" if event.type=='ONE' else "end"
        self._refresh(context)
        return {'RUNNING_MODAL'}
    if event.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','NDOF_MOTION','TRACKPADPAN','TRACKPADZOOM'}:
        return {'PASS_THROUGH'} if self.side is None else {'RUNNING_MODAL'}
    if event.type == 'LEFTMOUSE' and event.value == 'PRESS':
        guides = handle_guides(self.obj)
        candidates=[]
        for side, world in (("start",guides[0][2]),("end",guides[1][0])):
            pos = view3d_utils.location_3d_to_region_2d(self.region,self.rv3d,world)
            if pos is not None:
                candidates.append(((pos-xy).length,side))
        if candidates:
            distance,side=min(candidates,key=lambda item:(round(item[0],1),item[1]!=self.preferred))
            if distance <= 13 * context.preferences.system.ui_scale:
                self.last_mouse=local_mouse(self.region,self.rv3d,self.obj.matrix_world,xy)
                if self.last_mouse is not None:
                    self.side=side
                    p=self.parameters()
                    self.offset=Vector((p["bezier_"+side+"_x"],p["bezier_"+side+"_y"]))
                    self.raw_offset=self.offset.copy()
                    self._refresh(context)
        return {'RUNNING_MODAL'}
    if event.type == 'LEFTMOUSE' and event.value == 'RELEASE':
        self.side=None
        self.last_mouse=None
        self._refresh(context)
        return {'RUNNING_MODAL'}
    if self.side and event.type == 'MOUSEMOVE':
        mouse=local_mouse(self.region,self.rv3d,self.obj.matrix_world,xy)
        if mouse is not None and self.last_mouse is not None:
            self.raw_offset += (mouse-self.last_mouse) * (.1 if event.shift else 1.0)
            self.last_mouse=mouse
            self.offset=self.raw_offset.copy()
            try:
                if getattr(event,"ctrl",False) and not getattr(event,"alt",False):
                    from . import construction_snap
                    step=construction_snap.grid_step(context.scene.cpc_settings,event)
                    frame=self.obj.matrix_world
                    bp=self.obj.data.splines[0].bezier_points[0 if self.side=="start" else -1]
                    world=frame @ (bp.co+self.offset.to_3d())
                    point=Vector(construction_snap.snap_xy(world,context.scene.cursor.location,step))
                    point.z=world.z
                    self.offset=(frame.inverted_safe()@point-bp.co).to_2d()
                self.apply_offset(context)
                self._refresh(context)
            except Exception as exc:
                self.report({"ERROR"},str(exc))
                return self._finish(context,True)
    return {'RUNNING_MODAL'}


def _menu(self, context):
    self.layout.operator_context='INVOKE_DEFAULT'
    self.layout.operator(CPC_OT_EditBezierHandles.bl_idname)


def register():
    bpy.utils.register_class(CPC_OT_EditBezierHandles)
    bpy.types.VIEW3D_MT_object.append(_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_menu)
    bpy.utils.unregister_class(CPC_OT_EditBezierHandles)
