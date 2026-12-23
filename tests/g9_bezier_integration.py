"""Native Blender integration for non-destructive Bézier subdivision."""
import importlib
import sys
import unittest
from pathlib import Path
import bpy
from mathutils import Vector
from types import SimpleNamespace, MethodType

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
pkg=importlib.import_module(ROOT.name)
pkg.register()
geometry=importlib.import_module(ROOT.name+".geometry")
library=importlib.import_module(ROOT.name+".library")
operators=importlib.import_module(ROOT.name+".operators")
draw_geometry=importlib.import_module(ROOT.name+".draw_geometry")
curve_point_tools=importlib.import_module(ROOT.name+".curve_point_tools")
viewport_overlay=importlib.import_module(ROOT.name+".viewport_overlay")


class InsertPoint(unittest.TestCase):
    def setUp(self):
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        self.ctx=bpy.context
        self.settings=self.ctx.scene.cpc_settings
        self.settings.build_session_id="g9"
        self.settings.editing_profile_id=""
        self.coll=library.ensure_builder_collection(self.ctx.scene)

    def make_curve(self,cyclic=False):
        curve=bpy.data.curves.new("TestCurve","CURVE")
        curve.dimensions='2D'
        s=curve.splines.new('BEZIER')
        s.bezier_points.add(2)
        for i,p in enumerate(s.bezier_points):
            p.handle_left_type=p.handle_right_type='FREE'
            p.co=(i, i%2,0)
            p.handle_left=p.co+Vector((-.3,.25,0))
            p.handle_right=p.co+Vector((.45,.2,0))
            p.radius=i+1
        s.use_cyclic_u=cyclic
        obj=bpy.data.objects.new("TestCurve",curve)
        self.coll.objects.link(obj)
        obj.select_set(True);self.ctx.view_layer.objects.active=obj
        self.ctx.view_layer.update()
        return obj,s

    def controls(self,s,index):
        a,b=s.bezier_points[index],s.bezier_points[(index+1)%len(s.bezier_points)]
        return (a.co.copy(),a.handle_right.copy(),b.handle_left.copy(),b.co.copy())

    def point(self,c,t):
        u=1-t
        return u**3*c[0]+3*u*u*t*c[1]+3*u*t*t*c[2]+t**3*c[3]

    def insert(self,index,t):
        self.assertIn("insert_curve_point",dir(bpy.ops.cpc))
        return bpy.ops.cpc.insert_curve_point(spline_index=0,segment_index=index,parameter=t)

    def assert_split(self,old,left,right,t):
        for i in range(101):
            q=i/100
            p=self.point(old,q)
            actual=self.point(left,q/t) if q<=t else self.point(right,(q-t)/(1-t))
            self.assertLess((p-actual).length,2e-6)

    def test_draw_drag_freezes_snapped_anchor_and_retains_aligned_handles(self):
        op=operators.CPC_OT_DrawProfile
        state=SimpleNamespace(_start=None,_start_hit=None,_start_tangent=None,_start_handle=None,
            _start_direction=None,_pending_handle=None,_raw_target=Vector((.01,0,0)),_target=(0.,0.),
            _history=[],_candidate=None,_candidate_hit=None,_drag=None,_mode='BEZIER',_axis='',
            _typed='',_error='',_origin=Vector((0,0,0)),_OWNER="DRAW_PROFILE")
        for name in ("_spans","_end","_outgoing_handle","_aligned_indices","_world","_hud",
                     "_begin_bezier_drag","_update_bezier_drag","_finish_bezier_drag","_accept"):
            setattr(state,name,MethodType(getattr(op,name),state))
        # Synthetic projection: pixels to world, with snapped anchor offset
        # from raw click. All drag, history, HUD and geometry paths are real.
        state._pointer_world=lambda ctx,event,region:Vector((event.mouse_x/100,event.mouse_y/100,0))
        evt=lambda x,y:SimpleNamespace(mouse_x=x,mouse_y=y)
        try:
            self.assertTrue(state._begin_bezier_drag(evt(1,0)))
            state._finish_bezier_drag(self.ctx,evt(31,0),None)
            self.assertEqual(state._start,(0.,0.))
            self.assertAlmostEqual(state._start_handle[0],.30,places=6)
            state._target=(1.,1.);state._raw_target=Vector((1,1,0))
            state._candidate=draw_geometry.bezier_span(state._end(),state._target,start_handle=state._outgoing_handle())
            self.assertTrue(state._begin_bezier_drag(evt(100,100)))
            state._finish_bezier_drag(self.ctx,evt(100,140),None)
            state._target=(2.,1.);state._raw_target=Vector((2,1,0))
            state._candidate=draw_geometry.bezier_span(state._end(),state._target,start_handle=state._outgoing_handle())
            self.assertTrue(state._begin_bezier_drag(evt(200,100)))
            state._finish_bezier_drag(self.ctx,evt(200,100),None)
            spec=draw_geometry.bezier_spec(state._spans(),aligned_indices=state._aligned_indices())
            obj=geometry.create_custom_bezier_part("Draw Test",spec,self.coll)
            points=obj.data.splines[0].bezier_points
            self.assertEqual(len(points),3)
            self.assertEqual(points[1].handle_left_type,"ALIGNED")
            self.assertLess((points[1].handle_left-Vector((1,.6,0))).length,2e-6)
            self.assertLess((points[1].handle_right-Vector((1,1.4,0))).length,2e-6)
            self.assertEqual(points[2].handle_left_type,"FREE")
        finally:
            viewport_overlay.clear_modal("DRAW_PROFILE")

    def test_screen_pick_refines_actual_cubic_and_ignores_anchor(self):
        obj,s=self.make_curve()
        project=lambda p:Vector((100*p.x,100*p.y))
        controls=self.controls(s,0)
        mouse=project(self.point(controls,.37))
        hit=curve_point_tools.pick_point(obj,project,mouse)
        self.assertIsNotNone(hit)
        self.assertEqual(hit[1:3],(0,0))
        self.assertAlmostEqual(hit[3],.37,places=4)
        self.assertIsNone(curve_point_tools.pick_point(obj,project,project(controls[0])))

    def test_object_menu_makes_insert_searchable(self):
        layout=SimpleNamespace(operators=[])
        layout.operator=lambda name,**kwargs:layout.operators.append(name)
        callbacks=getattr(bpy.types.VIEW3D_MT_object.draw,"_draw_funcs",())
        for callback in callbacks:
            if callback.__module__==curve_point_tools.__name__:
                callback(SimpleNamespace(layout=layout),self.ctx)
        self.assertIn("cpc.insert_curve_point",layout.operators)
        self.assertEqual(layout.operator_context,"INVOKE_DEFAULT")

    def test_automatic_handles_preserve_adjacent_curve_shape(self):
        obj,s=self.make_curve()
        for p in s.bezier_points:p.handle_left_type=p.handle_right_type='AUTO'
        self.ctx.view_layer.update()
        old=self.controls(s,0)
        other=self.controls(s,1)
        self.assertEqual(self.insert(0,.5),{'FINISHED'})
        s=obj.data.splines[0]
        self.assert_split(old,self.controls(s,0),self.controls(s,1),.5)
        for a,b in zip(other,self.controls(s,2)):
            self.assertLess((a-b).length,2e-6)

    def test_insert_open_curve_preserves_shape_and_other_span(self):
        obj,s=self.make_curve()
        old=self.controls(s,0)
        other=self.controls(s,1)
        self.assertEqual(self.insert(0,.37),{'FINISHED'})
        s=obj.data.splines[0]
        self.assertEqual(len(s.bezier_points),4)
        self.assert_split(old,self.controls(s,0),self.controls(s,1),.37)
        self.assertEqual(self.controls(s,2),other)
        self.assertAlmostEqual(s.bezier_points[1].radius,1.37,places=6)
        self.assertTrue(s.bezier_points[1].select_control_point)

    def test_insert_cyclic_closing_span(self):
        obj,s=self.make_curve(True)
        old=self.controls(s,2)
        self.assertEqual(self.insert(2,.25),{'FINISHED'})
        s=obj.data.splines[0]
        self.assertTrue(s.use_cyclic_u)
        self.assertEqual(len(s.bezier_points),4)
        self.assert_split(old,self.controls(s,2),self.controls(s,3),.25)

    def test_insert_custom_part_survives_commit_reopen(self):
        obj,s=self.make_curve()
        obj["cpc_part"]=True;obj["cpc_custom_bezier"]=True
        obj["cpc_component_id"]="g9-custom"
        obj["cpc_build_session_id"]="g9";obj["cpc_seq"]=1
        self.assertEqual(self.insert(0,.4),{'FINISHED'})
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Inserted"),{'FINISHED'})
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        reopened=self.ctx.object
        self.assertTrue(reopened.get("cpc_custom_bezier"))
        self.assertEqual(len(reopened.data.splines[0].bezier_points),4)

    def test_parametric_part_is_not_overwritten(self):
        obj,s=self.make_curve()
        obj["cpc_part"]=True;obj["cpc_parametric"]=True
        with self.assertRaises(RuntimeError): self.insert(0,.5)
        self.assertEqual(len(s.bezier_points),3)


result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(InsertPoint))
pkg.unregister()
if not result.wasSuccessful(): raise SystemExit(1)
