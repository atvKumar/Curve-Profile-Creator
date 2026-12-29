"""Disposable file test for saved edge assignments, re-selection and topology changes."""
import bpy,bmesh,sys,importlib,tempfile
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import user_profiles as lib, edge_sets,geometry as g
c=bpy.context
with tempfile.TemporaryDirectory() as folder:
    s=c.scene.cpc_settings
    s.user_profile_library_path=folder
    s.smooth_by_angle=False
    geo=dict(splines=[dict(type='POLY',cyclic=False,points=[dict(co=[0,y,0,1]) for y in (0,.04)])])
    profile=lib._new_curve_from_geometry(geo,'Bead',c.scene.collection)
    s.active_profile=profile
    ident=lib.save_profile_preset(profile,s,'Bead',pkg.EXTENSION_VERSION)['identifier']
    mesh=c.object
    assert mesh.type=='MESH'
    bpy.ops.cpc.edge_set(action='RETURN')
    assert c.mode=='EDIT_MESH'
    bpy.ops.mesh.select_all(action='DESELECT')
    bm=bmesh.from_edit_mesh(mesh.data)
    bm.edges.ensure_lookup_table()
    bm.edges[0].select_set(True)
    bmesh.update_edit_mesh(mesh.data)
    s.user_profile_selected=ident
    bpy.ops.cpc.load_user_profile()
    assert c.object==mesh and c.mode=='EDIT_MESH'
    bpy.ops.cpc.edge_set(action='SAVE',label='Top Trim')
    mesh.cpc_edge_sets[0].included=False
    s.sweep_keep_edit=False
    bpy.ops.cpc.sweep_selected_edges()
    sweep=c.object
    assert sweep.type=='CURVE' and sweep.cpc_edge_source==mesh
    bpy.ops.cpc.edge_set(action='RETURN')
    assert c.object==mesh and c.mode=='EDIT_MESH'
    bpy.ops.object.mode_set(mode='OBJECT')
    name=mesh.name
    fn=str(Path(folder)/'SavedSets.blend')
    bpy.ops.wm.save_as_mainfile(filepath=fn)
    bpy.ops.wm.open_mainfile(filepath=fn)
    obj=bpy.data.objects[name]
    item=obj.cpc_edge_sets[0]
    assert not item.included
    assert item.name=='Top Trim' and item.profile and item.count==1
    assert g.profile_users(item.profile)[0].cpc_edge_source==obj
    obj.location.x+=3
    c.view_layer.update()
    bpy.ops.cpc.edge_set(action='SWEEP')
    assert len(g.profile_users(item.profile))==2
    assert abs(g.profile_users(item.profile)[0].location.x-g.profile_users(item.profile)[1].location.x)==3
    bpy.ops.cpc.edge_set(action='RECALL')
    bm=bmesh.from_edit_mesh(obj.data)
    assert sum(e.select for e in bm.edges)==1
    bm.verts.new((2,2,2))
    bmesh.update_edit_mesh(obj.data)
    try:edge_sets.resolve(obj,item)
    except ValueError as exc:assert 'topology' in str(exc)
    else:raise AssertionError('Changed topology accepted')
    bpy.ops.object.mode_set(mode='OBJECT')
    print('Edge set persistence passed')
pkg.unregister()
