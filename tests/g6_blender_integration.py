"""Run in a disposable empty Blender file, CPC enabled. G6 runtime gate."""
import bpy
import importlib
import math
from mathutils import Vector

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
hash_before=u.curve_authority_hash(source)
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
same=opt.build_copy(ctx,source,6,{"spline-1-span-1":8},copy)
assert same==copy and copy_path.data.bevel_object==copy
assert abs(copy.data.splines[0].points[1].co.x-.125)<1e-6
assert u.curve_authority_hash(source)==hash_before
p.set_profile_placement_state(s,ctx,copy,uniform_scale=2.)
opt.build_copy(ctx,source,4,{},copy)
assert abs(copy.data.splines[0].points[1].co.x-2.)<1e-6
assert u.curve_authority_hash(source)==hash_before
source.cpc_cross_section_resolution=5
assert source.data.resolution_u==5
assert copy.data.splines[0].type=='POLY'
print("G6 smoke PASS: copy isolation, override, rebuild, placement, native resolution")
# UV comparison is a separate release gate: inspect actual mesh UV layers and
# matching junction UV coordinates for original_path and copy_path in Blender.
