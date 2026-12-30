"""Batch edge set regression checks in a disposable Blender scene."""
import sys,unittest,importlib
from unittest.mock import patch
from pathlib import Path
import bpy,bmesh
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import assemblies as a,geometry as g,edge_sets as es,user_profiles as lib
c=bpy.context
s=c.scene.cpc_settings

class Batch(unittest.TestCase):
    def setUp(self):
        bpy.ops.object.select_all(action='DESELECT')
        mesh=bpy.data.meshes.new("Test")
        mesh.from_pydata([(i,0,z) for z in range(3) for i in range(2)],[(0,1),(2,3),(4,5)],[])
        obj=bpy.data.objects.new("Room",mesh)
        c.scene.collection.objects.link(obj)
        obj.select_set(True)
        c.view_layer.objects.active=obj
        self.obj=obj
        section=dict(splines=[dict(type="POLY",points=[dict(co=[0,v,0,1]) for v in [0,.03]])])
        self.bead=lib._new_curve_from_geometry(section,'Bead',c.scene.collection)
        member=a.member(dict(name='Bead',geometry=section))
        self.crown=a.commit(c,dict(a.empty(c),members=[member,dict(member,id=a.uid(),x=.03)]),'Crown')
        bpy.ops.object.select_all(action='DESELECT')
        obj.select_set(True)
        c.view_layer.objects.active=obj
        s.active_profile=self.bead
        s.smooth_by_angle=False
        s.sweep_path_mode='AUTO'
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_mode(type='EDGE')
        for i,name in enumerate(('Base','Middle','Top')):
            bpy.ops.mesh.select_all(action='DESELECT')
            bm=bmesh.from_edit_mesh(mesh)
            bm.edges.ensure_lookup_table()
            bm.edges[i].select_set(True)
            bmesh.update_edit_mesh(mesh)
            bpy.ops.cpc.edge_set(action='SAVE',label=name)
        self.items=obj.cpc_edge_sets
        self.items[2].profile=self.crown
    def tearDown(self):
        if c.mode=='EDIT_MESH':bpy.ops.object.mode_set(mode='OBJECT')
    def run_op(self,action):
        self.assertEqual(bpy.ops.cpc.edge_set(action=action),{'FINISHED'})
    def test_mixed(self):
        self.run_op('BATCH')
        self.assertEqual(len(g.profile_users(self.bead)),2)
        self.assertEqual(len(g.profile_users(self.crown)),1)
        self.assertEqual(g.profile_users(self.crown)[0].location.z,2)
        self.assertEqual(c.object,self.obj)
        self.assertEqual(c.mode,'EDIT_MESH')
        self.assertEqual(g.selected_edge_paths_world(self.obj)[0][0].z,2)
        self.assertEqual(s.active_profile,self.bead)
    def test_subset(self):
        bpy.ops.object.mode_set(mode='OBJECT')
        self.run_op('NONE')
        self.items[1].included=True
        s.active_profile=self.crown
        self.run_op('ASSIGN')
        self.assertEqual([v.profile for v in self.items],[self.bead,self.crown,self.crown])
        self.assertFalse(g.profile_users(self.crown))
        s.active_profile=self.bead
        self.items[2].included=True
        self.run_op('ASSIGN_SWEEP')
        self.assertEqual(sorted(v.location.z for v in g.profile_users(self.bead)),[1,2])
        self.assertTrue(all(v.profile==self.bead for v in self.items))
        self.run_op('ALL')
        self.assertTrue(all(v.included for v in self.items))
    def test_invalid(self):
        self.items[2].profile=None
        with self.assertRaisesRegex(RuntimeError,'Top'):bpy.ops.cpc.edge_set(action='BATCH')
        self.assertFalse(g.profile_users(self.bead))
        self.items[1].edge_count=20
        s.active_profile=self.crown
        with self.assertRaisesRegex(RuntimeError,'Middle'):bpy.ops.cpc.edge_set(action='ASSIGN_SWEEP')
        self.assertFalse(g.profile_users(self.crown))
        self.assertEqual(self.items[0].profile,self.bead)
    def test_rollback(self):
        from curve_profile_creator import operators
        s.active_profile=self.crown
        before=len(bpy.data.curves)
        with patch.object(operators,'_finish_sweep_settings',side_effect=[None,ValueError("fault")]):
            with self.assertRaisesRegex(RuntimeError,'Middle'):bpy.ops.cpc.edge_set(action='ASSIGN_SWEEP')
        self.assertEqual(len(bpy.data.curves),before)
        self.assertFalse(g.profile_users(self.crown))
        self.assertEqual(self.items[0].profile,self.bead)
if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Batch))
    pkg.unregister()
    if not result.wasSuccessful():raise SystemExit(1)
