"""Parametric trim/split of the current CPC catalogue, real Blender objects."""
import importlib
import math
from pathlib import Path
import sys
import unittest
import bpy
from mathutils import Vector, Matrix

ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT.parent))
pkg=importlib.import_module(ROOT.name);pkg.register()
architecture,library,junctions,operators,point_tools=(importlib.import_module(ROOT.name+"."+n) for n in
    ("architectural_components","library","junctions","operators","curve_point_tools"))


class TrimSplit(unittest.TestCase):
    def setUp(self):
        for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
        self.ctx=bpy.context;self.settings=self.ctx.scene.cpc_settings
        self.settings.build_session_id="g10";self.settings.editing_profile_id=""
        self.coll=library.ensure_builder_collection(self.ctx.scene)
        self.settings.maintain_connected_parts=True

    def part(self,kind,params,location=(0,0,0)):
        proxy,parts,_,_=architecture.create_preview(self.ctx,kind,params)
        operators._remove_part_object(proxy)
        self.assertEqual(len(parts),1)
        obj=parts[0]
        obj["cpc_preview"]=False;obj["cpc_build_session_id"]="g10"
        obj["cpc_seq"]=len(self.coll.objects)
        architecture.initialise_instance(parts,kind,params)
        obj.matrix_world=Matrix.Translation(location)
        self.ctx.view_layer.update()
        for selected in self.ctx.selected_objects:selected.select_set(False)
        obj.select_set(True);self.ctx.view_layer.objects.active=obj
        return obj

    def action(self,action,index,t):
        self.assertIn("action",bpy.ops.cpc.insert_curve_point.get_rna_type().properties.keys())
        r=bpy.ops.cpc.insert_curve_point(action=action,spline_index=0,segment_index=index,parameter=t)
        self.ctx.view_layer.update();return r

    def close(self,a,b):
        for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=5)

    def test_trim_line_nearest_end_preserves_component_id(self):
        a=self.part("LINE_PROFILE",{"width":.04})
        identity=a["cpc_component_id"]
        self.assertEqual(self.action("TRIM",0,.75),{'FINISHED'})
        self.assertEqual(a["cpc_component_id"],identity)
        self.assertAlmostEqual(a.cpc_arch_width,.03,places=6)
        self.close(library.object_endpoint_world(a,0),(0,0,0))
        self.close(library.object_endpoint_world(a,1),(.03,0,0))

    def test_trim_attached_end_refused_without_moving_neighbor(self):
        a=self.part("LINE_PROFILE",{"width":.04})
        b=self.part("LINE_PROFILE",{"width":.01},(.04,0,0))
        junctions.connect_chain([a,b]);a.select_set(True);b.select_set(False);self.ctx.view_layer.objects.active=a
        with self.assertRaisesRegex(RuntimeError,"Detach"):
            self.action("TRIM",0,.75)
        self.assertAlmostEqual(a.cpc_arch_width,.04)
        self.close(library.object_endpoint_world(b,0),(.04,0,0))

    def test_split_torus_crown_into_two_ovolo_with_tangent_join(self):
        a=self.part("TORUS_PROFILE",{"width":.04,"height":.02,"arc_construction_mode":"ARC_DEPTH","arc_depth":.02})
        self.assertEqual(self.action("SPLIT",0,1.),{'FINISHED'})
        parts=operators._active_builder_parts(self.ctx.scene,self.settings)
        self.assertEqual(len(parts),2)
        self.assertTrue(all(p["cpc_arch_component_id"]=="OVOLO_PROFILE" for p in parts))
        left,right=parts
        self.close(library.object_endpoint_world(left,0),(0,0,0))
        self.close(library.object_endpoint_world(left,1),(.02,.02,0))
        self.close(library.object_endpoint_world(right,0),(.02,.02,0))
        self.close(library.object_endpoint_world(right,1),(.04,0,0))
        self.assertEqual(junctions.endpoint_id(left,1),junctions.endpoint_id(right,0))
        self.assertTrue(junctions.endpoint_id(left,1))
        self.assertLess((library.object_endpoint_outward_world(left,1)+library.object_endpoint_outward_world(right,0)).length,1e-5)
        for p in parts:
            radius=p.cpc_arch_arc_depth*.5+p.cpc_arch_width**2/(8*p.cpc_arch_arc_depth)
            self.assertAlmostEqual(radius,.02,places=6)
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Split Torus"),{'FINISHED'})
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        self.assertEqual(len(operators._active_builder_parts(self.ctx.scene,self.settings)),2)

    def test_split_with_both_outer_connections(self):
        pre=self.part("LINE_PROFILE",{"width":.01},(-.01,0,0))
        a=self.part("TORUS_PROFILE",{"width":.04,"height":.02,"arc_construction_mode":"ARC_DEPTH","arc_depth":.02})
        b=self.part("LINE_PROFILE",{"width":.01},(.04,0,0))
        junctions.connect_chain([pre,a,b])
        start_id,end_id=junctions.endpoint_id(a,0),junctions.endpoint_id(a,1)
        self.ctx.view_layer.objects.active=a;a.select_set(True);b.select_set(False)
        self.assertEqual(self.action("SPLIT",0,.5),{'FINISHED'})
        pre,left,right,post=operators._active_builder_parts(self.ctx.scene,self.settings)
        self.assertEqual(left,a);self.assertEqual(post,b)
        self.assertEqual(junctions.endpoint_id(left,0),start_id)
        self.assertEqual(junctions.endpoint_id(right,1),end_id)
        self.assertEqual(junctions.endpoint_id(pre,1),start_id)
        self.assertEqual(junctions.endpoint_id(post,0),end_id)
        for p in (left,right):
            r=p.cpc_arch_arc_depth*.5+p.cpc_arch_width**2/(8*p.cpc_arch_arc_depth)
            self.assertAlmostEqual(r,.02,places=6)
        self.close(library.object_endpoint_world(right,1),(.04,0,0))
        self.close(library.object_endpoint_world(pre,0),(-.01,0,0))
        self.close(library.object_endpoint_world(post,1),(.05,0,0))

    def test_trim_start_preserves_connected_end(self):
        a=self.part("LINE_PROFILE",{"width":.04})
        b=self.part("LINE_PROFILE",{"width":.01},(.04,0,0))
        junctions.connect_chain([a,b])
        old_id=junctions.endpoint_id(a,1)
        self.ctx.view_layer.objects.active=a;a.select_set(True);b.select_set(False)
        self.assertEqual(self.action("TRIM",0,.25),{'FINISHED'})
        self.assertEqual(junctions.endpoint_id(a,1),old_id)
        self.close(library.object_endpoint_world(a,0),(.01,0,0))
        self.close(library.object_endpoint_world(a,1),(.04,0,0))
        self.close(library.object_endpoint_world(b,1),(.05,0,0))

    def test_ellipse_crown_preserves_original_cubics(self):
        a=self.part("TORUS_PROFILE",{"width":.04,"height":.012,
                   "shape_mode":"ELLIPSE","arc_construction_mode":"FULLNESS","fullness":.75})
        pts=a.data.splines[0].bezier_points
        original=[tuple(a.matrix_world@v for v in (p.co,p.handle_right,q.handle_left,q.co))
                  for p,q in zip(pts, list(pts)[1:])]
        self.assertEqual(self.action("SPLIT",0,1.),{'FINISHED'})
        for part,controls in zip(operators._active_builder_parts(self.ctx.scene,self.settings),original):
            p,q=part.data.splines[0].bezier_points
            actual=[part.matrix_world@v for v in (p.co,p.handle_right,q.handle_left,q.co)]
            for v,w in zip(actual,controls):self.close(v,w)

    def test_reflected_rotated_cavetto_trim(self):
        a=self.part("CAVETTO_PROFILE",{"width":.04,"height":.04,
                   "arc_construction_mode":"FULLNESS","shape_mode":"CIRCLE","fullness":1.})
        a.matrix_world=Matrix.Translation((.1,.2,0)) @ Matrix.Rotation(.67,4,'Z') @ Matrix.Diagonal((-1.,1.,1.,1.))
        self.ctx.view_layer.update()
        end=library.object_endpoint_world(a,1).copy()
        self.assertEqual(self.action("TRIM",0,.25),{'FINISHED'})
        self.close(library.object_endpoint_world(a,1),end)
        r=a.cpc_arch_arc_depth*.5+a.cpc_arch_width**2/(8*a.cpc_arch_arc_depth)
        self.assertAlmostEqual(r,.04,places=6)

    def test_existing_internal_anchor_is_pickable_in_parametric_mode(self):
        a=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        project=lambda p:Vector((1000*p.x,1000*p.y))
        crown=a.matrix_world @ a.data.splines[0].bezier_points[1].co
        hit=point_tools.pick_point(a,project,project(crown),allow_internal=True)
        self.assertEqual(hit[1:4],(0,0,1.))


result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(TrimSplit))
pkg.unregister()
if not result.wasSuccessful():raise SystemExit(1)
