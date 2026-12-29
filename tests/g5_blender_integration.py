"""Blender integration smoke. Run in a disposable empty file with CPC enabled.

In Blender's Python Console:
    exec(compile(open(r"<checkout>/tests/g5_blender_integration.py",encoding="utf-8").read(),"g5_blender_integration.py","exec"))

Creates a named fixture collection and leaves it for visual inspection.
Do not run in a production scene. Requires the extension to be installed.
"""
import bpy
import importlib
import math
from mathutils import Vector

assert bpy.context.mode=='OBJECT'
assert not bpy.data.objects, "Use a disposable empty file (delete default objects first)"
addons=[a.module for a in bpy.context.preferences.addons if a.module.split(".")[-1]=="curve_profile_creator"]
assert len(addons)==1,"Enable one CPC extension"
g=importlib.import_module(addons[0]+".geometry")
p=importlib.import_module(addons[0]+".properties")
ctx=bpy.context
s=ctx.scene.cpc_settings
coll=bpy.data.collections.new("G5_Smoke")
ctx.scene.collection.children.link(coll)

def select(obj,others=()):
    for item in list(ctx.selected_objects): item.select_set(False)
    for item in (*others,obj): item.select_set(True)
    ctx.view_layer.objects.active=obj
    ctx.view_layer.update()

def curve(name,coords,dimensions='3D'):
    data=bpy.data.curves.new(name,"CURVE")
    data.dimensions=dimensions
    g._add_vector_bezier_spline(data,[Vector(co) for co in coords])
    obj=bpy.data.objects.new(name,data);coll.objects.link(obj)
    return obj

profile=curve("G5_Profile",[(0,0,0),(.05,0,0),(.05,.03,0)],'2D')
profile["cpc_profile"]=True
profile["cpc_profile_id"]="g5-fixture"
s.active_profile=profile
s.smooth_by_angle=False
s.sweep_path_mode='AUTO'
s.fill_caps=False
s.path_resolution=8
s.sweep_keep_edit=False  # explicitly exercise the select-result workflow

# Mesh extraction and editable native path; original mesh survives.
mesh=bpy.data.meshes.new("G5_Source")
mesh.from_pydata([(0,0,2),(1,0,2),(1,1,2),(0,1,2),(2,0,2),(3,0,2)],[(0,1),(1,2),(2,3),(3,0),(4,5)],[])
mesh.update()
source=bpy.data.objects.new("G5_Source",mesh);coll.objects.link(source)
select(source)
bpy.ops.object.mode_set(mode='EDIT')
bpy.ops.mesh.select_all(action='SELECT')
assert 'FINISHED' in bpy.ops.cpc.sweep_selected_edges()
sweep=ctx.object
assert sweep!=source and source.data==mesh and len(mesh.edges)==5
assert sweep.data.dimensions=='2D' and abs(sweep.location.z-2)<1e-6
assert sorted(bool(sp.use_cyclic_u) for sp in sweep.data.splines)==[False,True]
assert sweep.data.bevel_object==profile

# Existing paths can share data initially; applying to one must isolate it.
a=curve("G5_Path_A",[(0,0,0),(1,0,0),(1,1,0)])
b=bpy.data.objects.new("G5_Path_B",a.data);coll.objects.link(b)
shared=a.data
select(a)
assert 'FINISHED' in bpy.ops.cpc.apply_profile_to_curve()
assert a.data!=shared and b.data==shared and b.data.bevel_object is None
select(b)
assert 'FINISHED' in bpy.ops.cpc.apply_profile_to_curve()
assert a.data.bevel_object==b.data.bevel_object==profile
# Non-node modifiers must never be probed for IDProperties.
unrelated=b.modifiers.new("G5 Unrelated Array", 'ARRAY')
assert not g.is_cpc_smooth_by_angle(unrelated)
assert 'FINISHED' in bpy.ops.cpc.read_sweep_settings()
assert not s.smooth_by_angle
assert b.modifiers.get(unrelated.name)==unrelated
b.modifiers.remove(unrelated)
s.path_resolution=13
assert a.data.resolution_u==8 and b.data.resolution_u==8
assert 'FINISHED' in bpy.ops.cpc.apply_sweep_settings()
assert b.data.resolution_u==13 and a.data.resolution_u==8

# Shared profile edits; then explicit independent profile.
select(b)
assert 'FINISHED' in bpy.ops.cpc.make_sweep_profile_independent()
ind=b.data.bevel_object
assert ind!=profile and ind.data!=profile.data
assert s.active_profile==ind and a.data.bevel_object==profile
old=tuple(profile.data.splines[0].bezier_points[-1].co)
p.set_profile_placement_state(s,ctx,ind,uniform_scale=2.)
assert tuple(profile.data.splines[0].bezier_points[-1].co)==old
assert abs(ind.data.splines[0].bezier_points[-1].co.x-old[0]*2)<1e-6

# Selecting a shared sweep after independence must target its actual profile.
# The creation pointer stays independent, while the UI proxies belong to the
# selected sweep profile and display its own stored placement.
select(a)
assert s.active_profile==ind and g.sweep_profile(ctx.object)==profile
assert abs(profile.cpc_placement_scale-1.)<1e-6
assert abs(ind.cpc_placement_scale-2.)<1e-6
ind_before=p._snapshot_curve_geometry(ind.data)
target=g.sweep_profile(ctx.object)
target.cpc_placement_scale=1.5
target.cpc_placement_rotation=math.radians(30)
target.cpc_placement_offset_x=.02
target.cpc_placement_offset_y=.01
assert abs(profile.cpc_placement_scale-1.5)<1e-6
assert abs(profile.cpc_placement_rotation-math.radians(30))<1e-6
assert abs(profile.cpc_placement_offset_x-.02)<1e-6
assert abs(profile.cpc_placement_offset_y-.01)<1e-6
assert 'FINISHED' in bpy.ops.cpc.flip_active_profile_x(selected_sweep=True)
assert 'FINISHED' in bpy.ops.cpc.flip_active_profile_y(selected_sweep=True)
assert 'FINISHED' in bpy.ops.cpc.rotate_active_profile_90(selected_sweep=True)
state=p.profile_transforms.profile_placement_state(profile)
assert state["flip_x"] and state["flip_y"]
assert abs(state["rotation"]-math.radians(120))<1e-6
assert a.data.bevel_object==sweep.data.bevel_object==profile
assert p._snapshot_curve_geometry(ind.data)==ind_before
assert s.active_profile==ind
select(b)
assert abs(g.sweep_profile(ctx.object).cpc_placement_scale-2.)<1e-6
assert abs(g.sweep_profile(ctx.object).cpc_placement_rotation)<1e-6
shared_before=p._snapshot_curve_geometry(profile.data)
g.sweep_profile(ctx.object).cpc_placement_scale=3.
assert p._snapshot_curve_geometry(profile.data)==shared_before
assert abs(ind.cpc_placement_scale-3.)<1e-6

# Native direction reversal preserves unrelated curve data.
select(b,(a,))
first=b.data.splines[0].bezier_points[0].co.copy()
last=b.data.splines[0].bezier_points[-1].co.copy()
assert 'FINISHED' in bpy.ops.cpc.reverse_sweep_path()
assert (b.data.splines[0].bezier_points[0].co-last).length<1e-6
assert (b.data.splines[0].bezier_points[-1].co-first).length<1e-6
assert a.type=='CURVE' and a.select_get()

# Explicit 2D rejects nonplanar local control points without changing the path.
nonplanar=curve("G5_3D_Path",[(0,0,0),(1,0,1)])
data=nonplanar.data
try:g.validate_existing_path_mode(data,'2D')
except ValueError:pass
else:raise AssertionError("Nonplanar 2D conversion must be rejected")
assert data.dimensions=='3D'

# Conversion affects only the active sweep, even with other objects selected.
select(b,(a,))
assert 'FINISHED' in bpy.ops.cpc.convert_sweep_to_mesh()
assert ctx.object.type=='MESH' and a.type=='CURVE' and source.type=='MESH'
print("G5 Blender smoke PASS: extraction, closure, isolation, settings, independent profile, reversal, planar guard, selected-only conversion")
