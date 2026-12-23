"""Contextual point insertion for authored Bézier curves.

The picked point subdivides the cubic with de Casteljau; no refitting,
parameter schema changes, or conversion to a sampled polyline.
"""
import math

import bpy
from bpy.props import EnumProperty, FloatProperty, IntProperty
from bpy_extras import view3d_utils
from mathutils import Vector

from . import connected_transforms, draw_geometry, junctions, parametric_point_tools, viewport_overlay

_OWNER = "INSERT_CURVE_POINT"


def _validate_object(obj):
    if not obj or obj.type != 'CURVE':
        raise ValueError("Select one editable Bézier curve")
    if obj.get("cpc_part") and not obj.get("cpc_custom_bezier"):
        raise ValueError("Insert on a custom Bézier, not a parametric CPC component")
    if obj.get("cpc_preview") or obj.get("cpc_parametric"):
        raise ValueError("Insert on a placed custom Bézier curve")
    if obj.get("cpc_profile"):
        raise ValueError("Reopen the profile and select its custom Bézier part")
    if obj.library or obj.data.library or obj.data.users > 1:
        raise ValueError("Make the curve local and single-user first")
    if obj.data.shape_keys or obj.modifiers:
        raise ValueError("Insert on the unmodified authored curve")
    if not any(s.type=='BEZIER' and len(s.bezier_points)>1 for s in obj.data.splines):
        raise ValueError("Select a curve with at least one Bézier span")
    if obj.get("cpc_part") and junctions.hosted_children(obj):
        # Hosted midpoint frames use sampled arclength; adding a span can
        # shift their numerical frame. Do not silently move those guests.
        raise ValueError("Detach hosted midpoint connections before inserting")


def _point_record(bp):
    return dict(co=tuple(bp.co),left=tuple(bp.handle_left),right=tuple(bp.handle_right),
                lt=bp.handle_left_type,rt=bp.handle_right_type,radius=bp.radius,
                tilt=bp.tilt,weight=bp.weight_softbody,hide=bp.hide)


def _set_coords(bp, rec):
    bp.co=rec["co"]
    bp.handle_left=rec["left"]
    bp.handle_right=rec["right"]


def _write_split(spline, index, parameter):
    count=len(spline.bezier_points)
    if spline.type!='BEZIER' or not 0<=index<(count if spline.use_cyclic_u else count-1):
        raise ValueError("Choose a valid Bézier span")
    records=[_point_record(bp) for bp in spline.bezier_points]
    next_index=(index+1)%count
    a,b=records[index],records[next_index]
    left,right=draw_geometry.split_cubic((a["co"],a["right"],b["left"],b["co"]),parameter)
    a["right"]=left[1]
    b["left"]=right[2]
    # Automatic/vector/aligned types could recompute the shortened handles
    # or their opposite sides. Freeze the adjacent anchors exactly.
    a["lt"]=a["rt"]=b["lt"]=b["rt"]="FREE"
    def mix(key):
        return (1-parameter)*a[key]+parameter*b[key]
    new=dict(co=left[-1],left=left[2],right=right[1],lt="FREE",rt="FREE",
             radius=mix("radius"),tilt=mix("tilt"),weight=mix("weight"),hide=False)
    insert_at=index+1
    records.insert(insert_at,new)
    spline.bezier_points.add(1)
    points=spline.bezier_points
    for bp in points:
        bp.handle_left_type=bp.handle_right_type='FREE'
    for bp,rec in zip(points,records):
        _set_coords(bp,rec)
        bp.radius=rec["radius"];bp.tilt=rec["tilt"];bp.weight_softbody=rec["weight"];bp.hide=rec["hide"]
    for bp,rec in zip(points,records):
        bp.handle_left_type=rec["lt"];bp.handle_right_type=rec["rt"]
    # Verify actual handles after Blender's native type rules. If a type
    # recalculates a coordinate, retain the authored coordinates over the
    # automatic rule. This is rare for anchors outside the split span.
    def changed(bp,rec):
        return any((v-Vector(rec[key])).length>max(1e-7,Vector(rec[key]).length*2e-7)
                   for v,key in ((bp.co,"co"),(bp.handle_left,"left"),(bp.handle_right,"right")))
    if any(changed(bp,rec) for bp,rec in zip(points,records)):
        for bp in points:
            bp.handle_left_type=bp.handle_right_type='FREE'
        for bp,rec in zip(points,records):
            _set_coords(bp,rec)
    if any(changed(bp,rec) for bp,rec in zip(points,records)):
        raise ValueError("Could not retain the Bézier shape")
    for i,bp in enumerate(points):
        bp.select_control_point=bp.select_left_handle=bp.select_right_handle=(i==insert_at)
    return insert_at


def insert_point(obj,spline_index,segment_index,parameter):
    _validate_object(obj)
    if not 0<=spline_index<len(obj.data.splines):
        raise ValueError("Choose a valid Bézier spline")
    if not math.isfinite(parameter) or not 1e-5<parameter<1-1e-5:
        raise ValueError("Choose a point between existing anchors")
    original=obj.data
    # Stage the edit on an independent curve datablock: a failed topology
    # operation cannot leave the user's existing curve half-subdivided.
    staged=original.copy()
    try:
        _write_split(staged.splines[spline_index],segment_index,float(parameter))
        for i,s in enumerate(staged.splines):
            if i==spline_index:continue
            if s.type=='BEZIER':
                for p in s.bezier_points:
                    p.select_control_point=p.select_left_handle=p.select_right_handle=False
            else:
                for p in s.points:p.select=False
    except Exception:
        bpy.data.curves.remove(staged)
        raise
    name=original.name
    obj.data=staged
    if original.users==0:
        bpy.data.curves.remove(original)
        staged.name=name
    obj.update_tag()
    connected_transforms.sync_object(obj)


def _cubic(controls,t):
    a,b,c,d=controls
    u=1-t
    return u*u*u*a+3*u*u*t*b+3*u*t*t*c+t*t*t*d


def _pixel_distance_to_segment(a,b,p):
    delta=b-a
    t=max(0.,min(1.,(p-a).dot(delta)/delta.length_squared)) if delta.length_squared>1e-12 else 0.
    return (a+t*delta-p).length_squared


def closest_parameter(controls,project,pixel,steps=40):
    """Coarse projected segments followed by exact cubic distance refinement."""
    samples=[project(_cubic(controls,i/steps)) for i in range(steps+1)]
    # Keep local minima so S-shaped or looping spans do not select the wrong
    # branch if the coarse chord crosses the pointer.
    distances=[_pixel_distance_to_segment(a,b,pixel) if a is not None and b is not None
               else math.inf for a,b in zip(samples,samples[1:])]
    minima=[i for i,d in enumerate(distances) if math.isfinite(d)
            and (i==0 or d<=distances[i-1]) and (i==steps-1 or d<=distances[i+1])]
    best=None
    def distance(t):
        p=project(_cubic(controls,t))
        return (p-pixel).length_squared if p is not None else math.inf
    for index in minima:
        low,high=max(0.,(index-1)/steps),min(1.,(index+2)/steps)
        for _ in range(24):
            m1=low+(high-low)/3;m2=high-(high-low)/3
            if distance(m1)<=distance(m2):high=m2
            else:low=m1
        t=(low+high)*.5
        d=distance(t)
        if best is None or d<best[0]:best=(d,t)
    if best is None:return None
    return best


def pick_point(obj,project,pixel,max_distance=12.,allow_internal=False):
    best=None
    matrix=obj.matrix_world
    # Parametric components may have authored interior anchors (e.g. a
    # Torus crown) that are valid trim/split targets, unlike insertion.
    if allow_internal:
        for si,spline in enumerate(obj.data.splines):
            if spline.type!='BEZIER' or spline.use_cyclic_u:continue
            for i in range(1,len(spline.bezier_points)-1):
                world=matrix @ spline.bezier_points[i].co
                screen=project(world)
                if screen is None:continue
                distance=(screen-pixel).length_squared
                if distance<=6.**2 and (best is None or distance<best[0]):
                    best=(distance,si,i-1,1.,world)
        if best is not None:return best
    for si,spline in enumerate(obj.data.splines):
        if spline.type!='BEZIER':continue
        points=spline.bezier_points
        n=len(points)
        if n<2:continue
        for index in range(n if spline.use_cyclic_u else n-1):
            a,b=points[index],points[(index+1)%n]
            controls=tuple(matrix @ v for v in (a.co,a.handle_right,b.handle_left,b.co))
            screen_controls=[project(v) for v in controls]
            if all(p is not None for p in screen_controls):
                if any(pixel[k]<min(p[k] for p in screen_controls)-max_distance or
                       pixel[k]>max(p[k] for p in screen_controls)+max_distance for k in (0,1)):
                    continue
            result=closest_parameter(controls,project,pixel)
            if result is None:continue
            distance,t=result
            if distance>max_distance**2 or not 1e-5<t<1-1e-5:continue
            # No pile of nearly coincident anchors from clicks on an endpoint.
            picked=_cubic(controls,t)
            hit=project(picked)
            endpoints=[project(controls[i]) for i in (0,3)]
            if hit is None or any(p is not None and (hit-p).length<4. for p in endpoints):continue
            if best is None or distance<best[0]:best=(distance,si,index,t,picked)
    return best


class CPC_OT_InsertCurvePoint(bpy.types.Operator):
    bl_idname="cpc.insert_curve_point"
    bl_label="CPC: Insert Curve Point"
    bl_description="Insert a Bézier point, or trim/split a supported parametric CPC component"
    bl_options={'REGISTER','UNDO'}

    action: EnumProperty(items=[
        ('INSERT','Insert','Subdivide an authored Bézier span'),
        ('CHOOSE','Choose','Choose Trim or Split'),
        ('TRIM','Trim','Trim the nearer endpoint to the picked point'),
        ('SPLIT','Split','Split into two editable CPC components')],
        default='INSERT',options={'HIDDEN','SKIP_SAVE'})
    spline_index: IntProperty(default=-1,options={'HIDDEN','SKIP_SAVE'})
    segment_index: IntProperty(default=-1,options={'HIDDEN','SKIP_SAVE'})
    parameter: FloatProperty(default=.5,min=0.,max=1.,options={'HIDDEN','SKIP_SAVE'})

    @classmethod
    def poll(cls,context):
        return context.mode=='OBJECT' and not viewport_overlay.interaction_active()

    def _cleanup(self,context):
        viewport_overlay.clear_modal(_OWNER)
        if context.workspace:context.workspace.status_text_set(None)

    def cancel(self,context):
        self._cleanup(context)

    def invoke(self,context,event):
        try:
            obj=context.object
            self._parametric=bool(obj and obj.get("cpc_part") and obj.get("cpc_parametric"))
            if self._parametric:
                parametric_point_tools.component_parameters(context,obj)
                if self.action not in {'TRIM','SPLIT'}:self.action='CHOOSE'
            else:
                _validate_object(obj)
                self.action='INSERT'
            if context.area is None or context.area.type!='VIEW_3D':
                raise ValueError("Run in the 3D Viewport")
            region=next((r for r in context.area.regions if r.type=='WINDOW'),None)
            if region is None:raise ValueError("A 3D viewport window is required")
        except ValueError as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}
        self._object_name=obj.name
        self._object_pointer=obj.as_pointer()
        self._area_ptr=context.area.as_pointer()
        self._region_ptr=region.as_pointer()
        self._hit=None
        viewport_overlay.begin_modal(_OWNER,title="Insert Curve Point",mode=self.action,
                                      area_ptr=self._area_ptr,region_ptr=self._region_ptr)
        hint="T Trim • S Split • Esc Cancel" if self._parametric else "Hover curve • Click Insert • Esc Cancel"
        viewport_overlay.update_modal(lines=[hint])
        context.workspace.status_text_set("Insert Curve Point | "+hint)
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def execute(self,context):
        try:
            if self.action in {'TRIM','SPLIT'}:
                if self.spline_index!=0:raise ValueError("Choose a component span")
                obj=context.object
                operation=parametric_point_tools.plan(context,obj,self.segment_index,self.parameter,self.action)
                parametric_point_tools.apply_plan(context,obj,operation)
            elif self.action=='INSERT':
                insert_point(context.object,self.spline_index,self.segment_index,self.parameter)
            else:raise ValueError("Choose Trim or Split")
        except (ValueError,RuntimeError) as exc:
            self.report({'ERROR'},str(exc));return {'CANCELLED'}
        context.view_layer.update()
        viewport_overlay.tag_redraw_all(context)
        self.report({'INFO'},{"INSERT":"Inserted Bézier point","TRIM":"Trimmed component","SPLIT":"Split component"}[self.action])
        return {'FINISHED'}

    def modal(self,context,event):
        if event.type=='WINDOW_DEACTIVATE' or (event.type in {'ESC','RIGHTMOUSE'} and event.value=='PRESS'):
            self._cleanup(context);return {'CANCELLED'}
        obj=context.object
        if not obj or obj.name!=self._object_name or obj.as_pointer()!=self._object_pointer or context.mode!='OBJECT':
            self._cleanup(context);return {'CANCELLED'}
        if context.area is None or context.area.as_pointer()!=self._area_ptr:return {'PASS_THROUGH'}
        region=next((r for r in context.area.regions if r.as_pointer()==self._region_ptr),None)
        if region is None:
            self._cleanup(context);return {'CANCELLED'}
        if event.type in {'MIDDLEMOUSE','WHEELUPMOUSE','WHEELDOWNMOUSE','TRACKPADPAN','TRACKPADZOOM'}:
            return {'PASS_THROUGH'}
        choosing=self._parametric and event.type in {'T','S'} and event.value=='PRESS'
        if choosing:
            self.action='TRIM' if event.type=='T' else 'SPLIT'
            context.workspace.status_text_set("Insert Curve Point | T Trim • S Split • Esc Cancel")
        click=event.type=='LEFTMOUSE' and event.value=='PRESS'
        if not click and not choosing and event.type not in {'MOUSEMOVE','INBETWEEN_MOUSEMOVE'}:
            return {'RUNNING_MODAL'}
        x,y=event.mouse_x-region.x,event.mouse_y-region.y
        inside=0<=x<region.width and 0<=y<region.height
        over_ui=any(r.type in {'UI','TOOLS','HEADER','TOOL_HEADER'} and r.width>1 and r.height>1
                    and r.x<=event.mouse_x<r.x+r.width and r.y<=event.mouse_y<r.y+r.height
                    for r in context.area.regions)
        if not inside or over_ui or viewport_overlay.hit_test_hud(x,y,area_ptr=self._area_ptr,region_ptr=self._region_ptr):
            self._hit=None
        else:
            rv3d=context.space_data.region_3d
            self._hit=pick_point(obj,lambda p:view3d_utils.location_3d_to_region_2d(region,rv3d,p),Vector((x,y)),allow_internal=self._parametric)
        marker=self._hit[-1] if self._hit else None
        valid=bool(self._hit)
        if self._parametric:
            hint="T Trim • S Split • Esc Cancel"
            if self.action=='CHOOSE':
                valid=False;detail="Choose Trim or Split"
            elif self._hit:
                try:
                    _,_,segment,t,_=self._hit
                    operation=parametric_point_tools.plan(context,obj,segment,t,self.action)
                    parametric_point_tools._check_trim_connection(obj,operation.trimmed_end)
                    marker=obj.matrix_world @ operation.point
                    detail=("Click Split" if self.action=='SPLIT' else
                            "Click Trim "+("Start" if operation.trimmed_end==0 else "End"))
                except (ValueError,RuntimeError) as exc:
                    valid=False;detail=str(exc)
            else:detail="Hover component — "+self.action.title()
            lines=[detail,hint]
        else:
            lines=["Click to insert • Esc Cancel" if self._hit else "Hover a Bézier span • Esc Cancel"]
        if click and valid:
            _,self.spline_index,self.segment_index,self.parameter,_=self._hit
            self._cleanup(context)
            return self.execute(context)
        viewport_overlay.update_modal(lines=lines,mode=self.action,
             snap_world=marker,snap_kind="ENDPOINT" if marker is not None else "")
        return {'RUNNING_MODAL'}


def _draw_insert_menu(self,context):
    self.layout.operator_context='INVOKE_DEFAULT'
    self.layout.operator(CPC_OT_InsertCurvePoint.bl_idname)


def register():
    bpy.utils.register_class(CPC_OT_InsertCurvePoint)
    bpy.types.VIEW3D_MT_object.append(_draw_insert_menu)


def unregister():
    bpy.types.VIEW3D_MT_object.remove(_draw_insert_menu)
    bpy.utils.unregister_class(CPC_OT_InsertCurvePoint)
