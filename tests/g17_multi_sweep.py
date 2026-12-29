"""Regression coverage for the preset browser, edge sets, and repeat sweeping."""
import bpy,bmesh,tempfile,sys,importlib,unittest
from pathlib import Path
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import assemblies as a, user_profiles as lib, geometry as geo
c=bpy.context
s=c.scene.cpc_settings
temp=tempfile.TemporaryDirectory()
s.user_profile_library_path=temp.name
spec=dict(type='POLY',cyclic=False,points=[dict(co=[x,0,0,1]) for x in [0,.1]])
profile=lib._new_curve_from_geometry(dict(splines=[spec]),'Trim',c.scene.collection)
pk=lib.save_profile_preset(profile,s,'Trim','0.6.0')['identifier']
m=a.member(lib.load_document(lib.metadata_for_identifier(s,pk)['preset_path']))
asm=a.commit(c,dict(a.empty(c),members=[m,dict(m,id=a.uid(),y=.02)]),'Trim Assembly')
ak=a.save(s,asm,'Trim','','')
def keys(settings):
    return [x[0] for x in lib.enum_items(settings,c)]
class Multi(unittest.TestCase):
    def test_filters(self):
        other=bpy.data.scenes.new('Second').cpc_settings
        other.user_profile_library_path=temp.name
        s.library_kind='PROFILE'
        other.library_kind='ASSEMBLY'
        self.assertEqual(keys(s),[pk])
        self.assertEqual(keys(other),[ak])
        s.user_profile_search='trim'
        for _ in range(3):
            for k,v in [('ALL',[pk,ak]),('PROFILE',[pk]),('ASSEMBLY',[ak])]:
                s.library_kind=k
                self.assertCountEqual(keys(s),v)
                self.assertIn(s.user_profile_selected,v)
        s.library_kind='ALL'
        s.user_profile_search=''
    def test_repeat(self):
        bpy.ops.object.select_all(action='DESELECT')
        mesh=bpy.data.meshes.new("Wall")
        mesh.from_pydata([(0,0,0),(2,0,0),(2,0,1),(0,0,1)],[(0,1),(2,3)],[])
        obj=bpy.data.objects.new('Wall',mesh)
        c.scene.collection.objects.link(obj)
        obj.select_set(True);c.view_layer.objects.active=obj
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        def select(i):
            bpy.ops.mesh.select_all(action='DESELECT')
            bm=bmesh.from_edit_mesh(mesh);bm.edges.ensure_lookup_table()
            bm.edges[i].select_set(True);bmesh.update_edit_mesh(mesh)
        s.active_profile=profile;s.smooth_by_angle=False
        select(0)
        self.assertEqual(bpy.ops.cpc.sweep_selected_edges(),{'FINISHED'})
        self.assertEqual(c.mode,'EDIT_MESH')
        self.assertEqual(c.object,obj)
        self.assertEqual(len(geo.profile_users(profile)),1)
        self.assertEqual(bpy.ops.cpc.edge_set(action='SAVE',label='Base'),{'FINISHED'})
        select(1)
        s.user_profile_selected=ak
        self.assertEqual(bpy.ops.cpc.load_user_profile(),{'FINISHED'})
        self.assertEqual(c.object,obj)
        loaded=s.active_profile
        self.assertTrue(loaded.get(a.KEY))
        bpy.ops.cpc.edge_set(action='SAVE',label='Top')
        bpy.ops.cpc.sweep_selected_edges()
        self.assertEqual(len(geo.profile_users(loaded)),1)
        self.assertEqual(geo.profile_users(loaded)[0].location.z,1)
        self.assertEqual(len(obj.cpc_edge_sets),2)
        obj.cpc_edge_set_index=0
        bpy.ops.cpc.edge_set(action='RECALL')
        self.assertEqual(s.active_profile,profile)
        self.assertEqual(geo.selected_edge_paths_world(obj)[0][0].z,0)
        obj.cpc_edge_sets[0].profile=loaded
        bpy.ops.cpc.edge_set(action='SWEEP')
        self.assertEqual(len(geo.profile_users(loaded)),2)
        self.assertEqual(len(geo.profile_users(profile)),1)
        bpy.ops.object.mode_set(mode='OBJECT')
        bpy.ops.cpc.edge_set(action='SWEEP')
        self.assertEqual(c.object,obj)
        self.assertEqual(len(geo.profile_users(loaded)),3)
        bpy.ops.cpc.edge_set(action='REMOVE')
        self.assertEqual(len(obj.cpc_edge_sets),1)
        self.assertEqual(len(mesh.edges),2)
if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Multi))
    pkg.unregister()
    temp.cleanup()
    if not result.wasSuccessful():raise SystemExit(1)
