"""Run in a disposable empty Blender file, CPC enabled. G6 runtime gate."""
import bpy
import importlib
import math
import json
from mathutils import Vector, Matrix

mods=[a.module for a in bpy.context.preferences.addons if a.module.split(".")[-1]=="curve_profile_creator"]
assert len(mods)==1
pkg=mods[0]
g=importlib.import_module(pkg+".geometry")
opt=importlib.import_module(pkg+".profile_optimizer")
u=importlib.import_module(pkg+".user_profiles")
p=importlib.import_module(pkg+".properties")
ctx=bpy.context
assert not bpy.data.objects,"Use disposable empty file"
s=ctx.scene.cpc_settings
coll=bpy.data.collections.new("G6_Test")
ctx.scene.collection.children.link(coll)
data=bpy.data.curves.new("G6_Source","CURVE")
data.dimensions='2D'
sp=data.splines.new('BEZIER')
sp.bezier_points.add(2)
for bp,co in zip(sp.bezier_points,[(0,0,0),(1,0,0),(2,1,0)]):
    bp.co=co
    bp.handle_left_type='FREE';bp.handle_right_type='FREE'
a,b,c=sp.bezier_points
a.handle_right=(1/3,0,0);b.handle_left=(2/3,0,0)
b.handle_right=(1.55,0,0);c.handle_left=(2,.45,0)
source=bpy.data.objects.new("G6_Source",data);coll.objects.link(source)
source["cpc_profile"]=True;source["cpc_profile_id"]="g6-source"
ctx.view_layer.update()
# Give the actual source one LINE and one CUSTOM_BEZIER recipe member.
# This tests component ownership rather than only the static-span fallback.
identity=[list(row) for row in Matrix.Identity(4)]
records=[
    {"id":"g6-line","name":"Fascia","primitive_id":"LINE","parameters":{"width":1.},
     "matrix_profile":identity,"sequence":0},
    {"id":"g6-arc","name":"Custom arc","component_type":"CUSTOM_BEZIER",
     "matrix_profile":identity,"sequence":1,"custom_bezier":{"version":1,"spline_type":"BEZIER",
     "cyclic":False,"points":[{"co":list(bp.co),"handle_left":list(bp.handle_left),
     "handle_right":list(bp.handle_right),"handle_left_type":"FREE","handle_right_type":"FREE"}
     for bp in (b,c)]}}
]
source["cpc_recipe_version"]=13
source["cpc_recipe_json"]=json.dumps(records)
source["cpc_recipe_frame_json"]=json.dumps(identity)
source["cpc_recipe_geometry_hash"]=u.curve_authority_hash(source)
hash_before=u.curve_authority_hash(source)
recipe_before=source["cpc_recipe_json"]
assert opt.source_geometry(source,s.merge_tolerance)[1]==[["g6-line","g6-arc"]]
s.active_profile=source
s.smooth_by_angle=False
def path(name):
    d=bpy.data.curves.new(name,"CURVE");d.dimensions='3D'
    g._add_vector_bezier_spline(d,[Vector((0,0,0)),Vector((0,0,2))])
    ob=bpy.data.objects.new(name,d);coll.objects.link(ob)
    g.apply_sweep_settings(ob,s,source)
    return ob
original_path=path("G6_original_sweep")
copy=opt.build_copy(ctx,source,6,{})
assert copy!=source and copy.data!=source.data
assert copy.cpc_optimize_source==source
assert u.curve_authority_hash(source)==hash_before
assert original_path.data.bevel_object==source
assert copy.data.splines[0].type=='POLY'
assert not copy.get("cpc_recipe_json")
first=copy.data.splines[0].points
assert abs(first[1].co.x-1.)<1e-6
copy_path=path("G6_copy_sweep");copy_path.data.bevel_object=copy
same=opt.build_copy(ctx,source,6,{"g6-line":8},copy)
assert same==copy and copy_path.data.bevel_object==copy
assert abs(copy.data.splines[0].points[1].co.x-.125)<1e-6
assert u.curve_authority_hash(source)==hash_before
p.set_profile_placement_state(s,ctx,copy,uniform_scale=2.)
opt.build_copy(ctx,source,4,{},copy)
assert abs(copy.data.splines[0].points[1].co.x-2.)<1e-6
assert u.curve_authority_hash(source)==hash_before
source.cpc_cross_section_resolution=5
assert source.data.resolution_u==5
assert source["cpc_recipe_json"]==recipe_before
assert p._profile_recipe_was_authoritative(source)
assert copy.data.splines[0].type=='POLY'
print("G6 smoke PASS: copy isolation, override, rebuild, placement, native resolution")
# Reset equal placement and compare actual UV coordinates of matching mesh
# vertices, including seam/corner duplicates. The probe reports, not assumes,
# equivalence. The release checklist requires the maintainer to review it.
p.set_profile_placement_state(s,ctx,copy,uniform_scale=1.)
opt.build_copy(ctx,source,6,{},copy)
ctx.view_layer.update()
def uv_snapshot(obj):
    dg=ctx.evaluated_depsgraph_get()
    eo=obj.evaluated_get(dg)
    mesh=eo.to_mesh(preserve_all_data_layers=True,depsgraph=dg)
    try:
        layer=mesh.uv_layers.active
        if not layer:
            return None,len(mesh.vertices)
        result={}
        for loop in mesh.loops:
            co=mesh.vertices[loop.vertex_index].co
            key=tuple(round(float(x),5) for x in co)
            uv=tuple(round(float(x),5) for x in layer.data[loop.index].uv)
            result.setdefault(key,set()).add(uv)
        return result,len(mesh.vertices)
    finally:
        eo.to_mesh_clear()
a_uv,a_n=uv_snapshot(original_path)
b_uv,b_n=uv_snapshot(copy_path)
if a_uv is None or b_uv is None:
    print("G6 UV GATE: REVIEW — one or both evaluated meshes have no active UV layer")
else:
    shared=set(a_uv)&set(b_uv)
    mismatches=sum(a_uv[k]!=b_uv[k] for k in shared)
    print(f"G6 UV GATE: {len(shared)} common positions; {mismatches} UV mismatches; vertices {a_n} -> {b_n}")
    if not shared or mismatches:
        print("G6 UV GATE: REVIEW REQUIRED — do not claim UV equivalence")
    else:
        print("G6 UV GATE: matching-position probe PASS (not a complete UV equivalence guarantee)")
