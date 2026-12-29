"""End-to-end registered operator smoke test, no real library or user scene needed."""
import sys, tempfile, json, importlib
from pathlib import Path
import bpy
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import assemblies as a, assembly_editor as ed, user_profiles as lib
c=bpy.context
s=c.scene.cpc_settings
area=next(ar for ar in c.screen.areas if ar.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
with tempfile.TemporaryDirectory() as folder,c.temp_override(area=area,region=region):
    s.user_profile_library_path=folder
    def pt(x,y,l=None,r=None):
        def co(t):return [t[0]*.001,t[1]*.001,0.]
        return dict(co=co((x,y)),handle_left=co(l or (x,y)),handle_right=co(r or (x,y)),handle_left_type='FREE',handle_right_type='FREE')
    def preset(name,pts):
        geo=dict(dimensions='2D',resolution_u=32,render_resolution_u=32,splines=[dict(type='BEZIER',cyclic=False,bezier_points=pts,resolution_u=32)])
        obj=lib._new_curve_from_geometry(geo,name,c.scene.collection)
        return lib.save_profile_preset(obj,s,name,"0.6.0",category="Cornice & Ceiling")['identifier']
    crown=preset('Crown',[pt(0,0),pt(78,0),pt(78,-10),pt(71,-10),pt(65,-16,(68,-10),(65,-42)),pt(24,-72,(24,-35),(24,-80)),pt(15,-80,(24,-80)),pt(15,-96),pt(0,-96)])
    bead=preset('Bead',[pt(0,0),pt(10,0,r=(14,0)),pt(17,-7,(17,-3),(17,-11)),pt(10,-14,(14,-14)),pt(0,-14)])
    assert bpy.ops.cpc.assembly(edit=False)=={'RUNNING_MODAL'}
    canvas=ed.session
    for ident,y in ((crown,0),(bead,-.098)):
        s.user_profile_selected=ident
        assert bpy.ops.cpc.assembly_action(cmd="ADD")=={'FINISHED'}
        canvas.update(ed.V((0,y)),True)
        canvas.reset()
        canvas.active['close']='DIRECT'
    canvas.add(a.board(.012,.112))
    canvas.update(ed.V((-.012,-.112)),True)
    canvas.reset()
    assert bpy.ops.cpc.assembly_commit()=={'FINISHED'}
    first=c.object
    original=first[a.KEY]
    assert len(first.data.splines)==2
    assert bpy.ops.cpc.save_assembly(name="Crown",category="Cornice",tags="demo")=={'FINISHED'}
    key=s.user_profile_selected
    assert key.endswith('.cpcassembly')
    assert lib.visible_count()==1
    s.library_kind="PROFILE"
    assert lib.visible_count()==2
    for ident in (crown,bead):lib.delete_preset(s,ident)
    s.library_kind="ASSEMBLY"
    s.user_profile_selected=key
    assert bpy.ops.cpc.load_user_profile()=={'FINISHED'}
    second=c.object
    assert second!=first and len(a.read(second)['members'])==3
    assert bpy.ops.cpc.assembly(edit=True)=={'RUNNING_MODAL'}
    assert bpy.ops.cpc.assembly_action(cmd="DELETE")=={'FINISHED'}
    assert bpy.ops.cpc.assembly_action(cmd="CANCEL")=={'FINISHED'}
    assert len(a.read(second)['members'])==3
    assert bpy.ops.cpc.assembly(edit=True)=={'RUNNING_MODAL'}
    assert bpy.ops.cpc.assembly_action(cmd="DELETE")=={'FINISHED'}
    assert bpy.ops.cpc.assembly_commit()=={'FINISHED'}
    assert len(a.read(second)['members'])==2 and first[a.KEY]==original
    assert a.save(s,second,'Changed','Cornice','demo',True)==key
    try:a.save(s,first,'Stale','','',True)
    except ValueError:pass
    else:raise AssertionError('stale overwrite should fail')
    assert lib.load_document(str(Path(folder)/key))['name']=='Changed'
    print('Assembly workflow passed')
pkg.unregister()
