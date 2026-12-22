"""CPC 0.5.1 assembly regression tests using real Blender curve objects.

Run from a source checkout:
blender -b --factory-startup --python-exit-code 1 --python tests/g7_assembly_integration.py
"""
import importlib
from pathlib import Path
import sys
import unittest
import math
import bpy
from mathutils import Matrix

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
pkg = importlib.import_module(ROOT.name)
pkg.register()
architectural_components, junctions, library, primitives, viewport_semantics = (importlib.import_module(ROOT.name+"."+name) for name in ("architectural_components","junctions","library","primitives","viewport_semantics"))

class Assembly(unittest.TestCase):
    def setUp(self):
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj, do_unlink=True)
        self.ctx = bpy.context
        self.settings = self.ctx.scene.cpc_settings
        self.settings.build_session_id = "g7-test"
        self.settings.editing_profile_id = ""
        self.settings.maintain_connected_parts = True
        self.settings.merge_tolerance = 0.00001
        self.coll = library.ensure_builder_collection(self.ctx.scene)

    def line(self, x=0, y=0, angle=0):
        obj = primitives.create_object("LINE", 1.0, 0.1)
        self.coll.objects.link(obj)
        obj["cpc_part"] = True
        obj["cpc_build_session_id"] = "g7-test"
        obj["cpc_seq"] = len(self.coll.objects)
        obj["cpc_anchor_index"] = 0
        obj.matrix_world = Matrix.Translation((x,y,0)) @ Matrix.Rotation(angle,4,'Z')
        self.ctx.view_layer.update()
        return obj

    def select(self, *objects, active=None):
        for obj in list(self.ctx.selected_objects):
            obj.select_set(False)
        for obj in objects:
            obj.select_set(True)
        self.ctx.view_layer.objects.active = active or objects[-1]

    def pt(self, obj, index):
        return library.object_endpoint_world(obj,index)

    def close(self, actual, expected):
        self.assertEqual(len(actual),len(expected))
        for a,b in zip(actual,expected):
            self.assertAlmostEqual(a,b,places=5)

    def action(self, action):
        self.assertIn("component_assembly",dir(bpy.ops.cpc),
                      "CPC assembly operator not registered")
        result = bpy.ops.cpc.component_assembly(action=action)
        self.ctx.view_layer.update()
        return result

    def test_flip_x_and_y_preserve_anchor_and_reflected_size(self):
        obj = self.line(2,3, math.pi/4)
        self.select(obj)
        start = self.pt(obj,0).copy(); end = self.pt(obj,1).copy()
        self.assertEqual(self.action("FLIP_X"),{'FINISHED'})
        self.close(self.pt(obj,0),start)
        self.close(self.pt(obj,1),(2*start.x-end.x,end.y,end.z))
        state = viewport_semantics.capture_edit_state(obj,'part_size')
        self.assertTrue(viewport_semantics.apply_edit_value(obj,'part_size',2,state,self.ctx))
        self.ctx.view_layer.update()
        self.close(self.pt(obj,0),start)
        self.close(self.pt(obj,1),(start.x-2*(end.x-start.x),start.y+2*(end.y-start.y),0))
        self.assertEqual(self.action("FLIP_Y"),{'FINISHED'})
        self.close(self.pt(obj,1),(start.x-2*(end.x-start.x),start.y-2*(end.y-start.y),0))

    def test_flip_twice_recovers_matrix_and_geometry(self):
        obj = self.line(2,3,0.4); self.select(obj)
        before = obj.matrix_world.copy()
        self.assertEqual(self.action("FLIP_X"),{'FINISHED'})
        self.assertEqual(self.action("FLIP_X"),{'FINISHED'})
        for a,b in zip(obj.matrix_world,before): self.close(a,b)

    def test_duplicate_preserves_internal_junction_without_external_link(self):
        a,b,c = self.line(),self.line(1),self.line(2)
        junctions.connect_chain([a,b,c]); self.select(b,c)
        self.assertEqual(self.action("DUPLICATE"),{'FINISHED'})
        clones=sorted(self.ctx.selected_objects,key=lambda x:x["cpc_seq"])
        self.assertEqual(len(clones),2)
        x,y=clones
        self.assertNotEqual(x.data,b.data)
        self.assertNotEqual(x["cpc_component_id"],b["cpc_component_id"])
        self.assertEqual(junctions.endpoint_id(x,0),"")
        self.assertTrue(junctions.endpoint_id(x,1))
        self.assertEqual(junctions.endpoint_id(x,1),junctions.endpoint_id(y,0))
        self.assertNotEqual(junctions.endpoint_id(x,1),junctions.endpoint_id(b,1))
        self.assertTrue(junctions.endpoint_id(a,1))
        self.close(self.pt(x,0),self.pt(b,0))

    def test_mirror_connected_chain_creates_independent_reflected_chain(self):
        a,b = self.line(), self.line(1,0,math.pi/4)
        junctions.connect_chain([a,b]); b["cpc_anchor_index"]=1
        self.select(a,b,active=b)
        pivot=self.pt(b,1).copy()
        self.assertEqual(self.action("MIRROR_X"),{'FINISHED'})
        clones=sorted(self.ctx.selected_objects,key=lambda x:x["cpc_seq"])
        self.assertEqual(len(clones),2)
        for src,clone in zip((a,b),clones):
            for i in (0,1):
                p=self.pt(src,i)
                self.close(self.pt(clone,i),(2*pivot.x-p.x,p.y,p.z))
            self.assertNotEqual(src["cpc_component_id"],clone["cpc_component_id"])
        x,y=clones
        self.assertEqual(junctions.endpoint_id(x,1),junctions.endpoint_id(y,0))
        self.assertEqual(junctions.endpoint_id(b,1),junctions.endpoint_id(y,1))
        self.assertNotEqual(junctions.endpoint_id(a,1),junctions.endpoint_id(x,1))

    def test_mirror_y_reflects_about_end_anchor(self):
        a=self.line(0,0,math.pi/3); a["cpc_anchor_index"]=1
        self.select(a); pivot=self.pt(a,1).copy(); start=self.pt(a,0).copy()
        self.assertEqual(self.action("MIRROR_Y"),{'FINISHED'})
        clone=self.ctx.object
        self.close(self.pt(clone,0),(start.x,2*pivot.y-start.y,start.z))
        self.close(self.pt(clone,1),pivot)

    def test_flip_rejects_connected_moving_end_until_detached(self):
        a,b=self.line(),self.line(1)
        junctions.connect_chain([a,b]); self.select(a)
        before=self.pt(a,1).copy()
        # Blender operator ERROR reports raise RuntimeError; refusal is expected.
        try: result=self.action("FLIP_X")
        except RuntimeError: result={'CANCELLED'}
        self.assertEqual(result,{'CANCELLED'})
        self.close(self.pt(a,1),before)
        self.assertEqual(self.action("DETACH"),{'FINISHED'})
        self.assertEqual(junctions.endpoint_id(a,1),"")
        self.assertEqual(self.action("FLIP_X"),{'FINISHED'})
        self.close(self.pt(b,0),(1,0,0))

    def test_cursor_snap_moves_selected_anchor_without_creating_junction(self):
        a=self.line(1,2); a["cpc_anchor_index"]=1
        self.select(a); self.ctx.scene.cursor.location=(5,7,0)
        self.assertEqual(self.action("CURSOR"),{'FINISHED'})
        self.close(self.pt(a,1),(5,7,0))
        self.close(self.pt(a,0),(4,7,0))
        self.assertFalse(junctions.endpoint_id(a,1))

    def test_mirror_commit_reopen_recommit(self):
        a,b = self.line(), self.line(1,0,math.pi/4)
        junctions.connect_chain([a,b]); b["cpc_anchor_index"]=1
        self.select(a,b,active=b)
        self.assertEqual(self.action("MIRROR_X"),{'FINISHED'})
        parts=sorted(self.coll.objects,key=lambda x:x["cpc_seq"])
        expected={p["cpc_component_id"]:[self.pt(p,i).copy() for i in (0,1)] for p in parts}
        self.settings.preserve_bezier=True
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Assembly Test"),{'FINISHED'})
        profile=self.settings.active_profile
        self.assertEqual(len(profile.data.splines),1)
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        self.ctx.view_layer.update()
        restored=[p for p in self.coll.objects if p.get("cpc_part") and not p.hide_get()]
        self.assertEqual(len(restored),4)
        for p in restored:
            for i in (0,1): self.close(self.pt(p,i),expected[p["cpc_component_id"]][i])
        self.assertEqual(bpy.ops.cpc.commit_profile(),{'FINISHED'})
        self.assertEqual(self.settings.active_profile,profile)
        self.assertEqual(len(profile.data.splines),1)

    def test_preview_fillet_angle_updates_real_curve_and_proxy(self):
        from types import SimpleNamespace
        from functools import partial
        from importlib import import_module
        operators=import_module(ROOT.name+".operators")
        recipes=import_module(ROOT.name+".architectural_recipes")
        op=operators.CPC_OT_PlaceArchitecturalComponent
        params=recipes.normalize_parameters("LINE_PROFILE",{"width":1.,
            "start_enabled":True,"end_enabled":True,"fillet_a":.2,
            "fillet_b":.3,"equal_fillets":False,"start_direction":"NEG_X",
            "end_direction":"POS_X"})
        proxy,parts,local,_=architectural_components.create_preview(self.ctx,"LINE_PROFILE",params)
        # Real preview objects; only isolated modal state replaces the window context.
        state=SimpleNamespace(_component_id="LINE_PROFILE",_arch_params=params,
            _obj=proxy,_parts=parts,_local_matrices=local,_dimension_mode="F",
            _dimension_field="start_angle",_packed_dimension_baseline=dict(params),
            _dimension_target=None)
        for name in ("_placement_parameter_map","_placement_parameter_descriptor"):
            setattr(state,name,partial(getattr(op,name),state))
        self.assertAlmostEqual(op._get_placement_dimension(state,"F"),math.pi)
        op._set_placement_dimension(state,self.ctx,"F",math.pi/2)
        self.ctx.view_layer.update()
        self.assertEqual(state._arch_params["start_direction"],"CUSTOM")
        self.close(self.pt(proxy,0),(0,0,0))
        self.close(self.pt(proxy,1),(1.3,-.2,0))
        self.close(self.pt(parts[0],1),(1.3,-.2,0))

    def test_custom_fillet_angles_available_after_placement_and_restore(self):
        params={"width":1.,"start_enabled":True,"end_enabled":True,
                "fillet_a":.2,"fillet_b":.3,"equal_fillets":False,
                "start_direction":"NEG_X","end_direction":"POS_X"}
        proxy,parts,_,_=architectural_components.create_preview(self.ctx,"LINE_PROFILE",params)
        bpy.data.objects.remove(proxy,do_unlink=True)
        a=parts[0]; a["cpc_preview"]=False; a["cpc_seq"]=1
        a["cpc_build_session_id"]="g7-test"; a["cpc_anchor_index"]=0
        architectural_components.initialise_instance(parts,"LINE_PROFILE",params)
        self.ctx.view_layer.update(); self.select(a)
        start=self.pt(a,0).copy()
        self.assertIn("end_angle",[f.field_id for f in viewport_semantics.shortcut_fields(a,"J")])
        field=viewport_semantics.field_by_id(a,"end_angle")
        self.assertEqual(field.kind,"ANGLE")
        self.assertAlmostEqual(field.value,0)
        state=viewport_semantics.capture_edit_state(a,"end_angle")
        self.assertTrue(viewport_semantics.apply_edit_value(a,"end_angle",-math.pi/2,state,self.ctx))
        self.ctx.view_layer.update()
        self.close(self.pt(a,0),start)
        self.close(self.pt(a,1),start+Matrix.Translation((1.2,-.3,0)).translation)
        self.assertEqual(a.cpc_arch_end_direction,"CUSTOM")
        self.assertTrue(viewport_semantics.apply_edit_value(a,"end_angle",0,state,self.ctx))
        self.ctx.view_layer.update()
        self.close(self.pt(a,1),start+Matrix.Translation((1.5,0,0)).translation)
        self.assertTrue(viewport_semantics.restore_edit_state(a,"end_angle",state,self.ctx))
        self.assertEqual(a.cpc_arch_end_direction,"POS_X")
        self.assertAlmostEqual(a.cpc_arch_fillet_b,.3)

    def test_packed_flip_remains_reflected_after_parameter_edit(self):
        proxy,parts,_,instance=architectural_components.create_preview(
            self.ctx,"V_GROOVE",{"width":1.,"height":.25})
        bpy.data.objects.remove(proxy,do_unlink=True)
        for i,p in enumerate(parts):
            p["cpc_preview"]=False; p["cpc_seq"]=i+1
            p["cpc_build_session_id"]="g7-test"; p["cpc_anchor_index"]=0
        junctions.connect_chain(parts)
        architectural_components.initialise_instance(parts,"V_GROOVE",{"width":1.,"height":.25})
        self.ctx.view_layer.update(); self.select(parts[0])
        self.assertEqual(self.action("DUPLICATE"),{'FINISHED'})
        clones=sorted(self.ctx.selected_objects,key=lambda x:x["cpc_seq"])
        self.select(clones[0]); pivot=self.pt(clones[0],0).copy()
        self.assertEqual(self.action("FLIP_X"),{'FINISHED'})
        params={"width":1.4,"height":.55}
        self.assertTrue(architectural_components.apply_parameters(clones[0],params,self.ctx))
        self.select(parts[0])
        self.assertTrue(architectural_components.apply_parameters(parts[0],params,self.ctx))
        self.ctx.view_layer.update()
        for src,clone in zip(parts,clones):
            for i in (0,1):
                p=self.pt(src,i)
                self.close(self.pt(clone,i),(2*pivot.x-p.x,p.y,p.z))

    def test_duplicate_expands_packed_component_with_new_instance(self):
        proxy,parts,_,instance=architectural_components.create_preview(
            self.ctx,"V_GROOVE",{"width":1.,"height":.25})
        bpy.data.objects.remove(proxy,do_unlink=True)
        for i,p in enumerate(parts):
            p["cpc_preview"]=False; p["cpc_seq"]=i+1
            p["cpc_build_session_id"]="g7-test"; p["cpc_anchor_index"]=0
        junctions.connect_chain(parts)
        architectural_components.initialise_instance(parts,"V_GROOVE",{"width":1.,"height":.25})
        self.ctx.view_layer.update(); self.select(parts[-1])
        self.assertEqual(self.action("DUPLICATE"),{'FINISHED'})
        clones=sorted(self.ctx.selected_objects,key=lambda x:x["cpc_seq"])
        self.assertEqual(len(clones),len(parts))
        self.assertEqual(len({p["cpc_arch_instance_id"] for p in clones}),1)
        self.assertNotEqual(clones[0]["cpc_arch_instance_id"],instance)
        self.assertTrue(clones[0]["cpc_arch_controller"])

result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Assembly))
pkg.unregister()
if not result.wasSuccessful(): raise SystemExit(1)
