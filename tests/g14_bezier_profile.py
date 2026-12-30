"""Free two-handle parametric component: native geometry and builder lifecycle."""
import importlib, sys, unittest
from types import SimpleNamespace
from pathlib import Path
import bpy
from mathutils import Matrix, Vector
ROOT=Path(__file__).resolve().parents[1];sys.path.insert(0,str(ROOT.parent))
pkg=importlib.import_module(ROOT.name);pkg.register()
def mod(name): return importlib.import_module(ROOT.name+"."+name)
recipes,sem,arch,library,junctions,operators,placement=(mod(n) for n in
    ("architectural_recipes","semantic_paths","architectural_components","library","junctions","operators","placement_parameters"))
KIND="BEZIER_PROFILE"
PARAMS={"width":.03,"bezier_start_x":-.006,"bezier_start_y":.018,"bezier_end_x":.008,"bezier_end_y":-.009}
class FreeBezier(unittest.TestCase):
    def setUp(self):
        for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
        s=bpy.context.scene.cpc_settings
        s.build_session_id="g14";s.editing_profile_id="";s.preserve_bezier=True;s.maintain_connected_parts=True
    def close(self,a,b):
        for x,y in zip(a,b):self.assertAlmostEqual(x,y,places=6)
    def part(self,kind,params,matrix):
        proxy,parts,_,_=arch.create_preview(bpy.context,kind,params)
        operators._remove_part_object(proxy)
        self.assertEqual(len(parts),1)
        obj=parts[0];obj["cpc_preview"]=False;obj["cpc_build_session_id"]="g14"
        obj["cpc_seq"]=len(library.ensure_builder_collection(bpy.context.scene).objects)
        arch.initialise_instance(parts,kind,params)
        obj.matrix_world=matrix
        bpy.context.view_layer.update()
        for selected in bpy.context.selected_objects:selected.select_set(False)
        obj.select_set(True);bpy.context.view_layer.objects.active=obj
        return obj
    def test_handle_stage(self):
        from unittest.mock import patch
        tool=mod("bezier_handle_tools")
        cls=operators.CPC_OT_PlaceArchitecturalComponent
        class Placement:
            modal=cls.modal
            _handle_stage=None
            _cleanup=cls._cleanup
            _finalize=cls._finalize
            _component_id=KIND
            _rotate_mode=_flip_x=_flip_y=False
            _dimension_mode=_snap_hit=None
            _dimension_numeric=""
            _scale=1.
            _rotation_offset=0.
            anchor_index=1
        ctx=SimpleNamespace(workspace=bpy.context.workspace,view_layer=bpy.context.view_layer,
            selected_objects=[],space_data=SimpleNamespace(region_3d=None),
            preferences=bpy.context.preferences,region=SimpleNamespace(x=0,y=0),area=None)
        for cancel in (True,False):
            op=Placement()
            op._arch_params=recipes.normalize_parameters(KIND,PARAMS)
            op._obj,op._parts,op._local_matrices,_=arch.create_preview(bpy.context,KIND,op._arch_params)
            a=op._parts[0]
            a["cpc_build_session_id"]="g14"
            a.matrix_world=Matrix.Rotation(.6,4,'Z')@Matrix.Diagonal((-1,1,1,1))
            frame=a.matrix_world.copy()
            def send(key,value="PRESS",x=0,shift=False):
                return op.modal(ctx,SimpleNamespace(type=key,value=value,mouse_x=x,mouse_y=0,shift=shift))
            with patch.object(operators.viewport_overlay,"update_modal") as hud, patch.object(tool.view3d_utils,
                    "location_3d_to_region_2d",side_effect=lambda r,v,w:Vector((0 if w.x<0 and w.y>0 else 100,0))), patch.object(
                    tool,"local_mouse",side_effect=lambda r,v,m,xy:xy*.001):
                self.assertEqual(send("LEFTMOUSE"),{"RUNNING_MODAL"})
                self.assertTrue(a.get("cpc_preview"))
                self.assertEqual(hud.call_args.kwargs["mode"],"Edit Handles")
                self.assertEqual(len(hud.call_args.kwargs["preview_chains"][0]),33)
                send("LEFTMOUSE","RELEASE")
                for x in (0,100):
                    send("LEFTMOUSE",x=x)
                    send("MOUSEMOVE",x=x+5,shift=x==100)
                    send("LEFTMOUSE","RELEASE",x=x+5)
                self.assertEqual(a.matrix_world,frame)
                pa,pb=a.data.splines[0].bezier_points
                self.close(pa.handle_right,(-.001,.018,0))
                self.close(pb.handle_left,(.0385,-.009,0))
                self.assertAlmostEqual(op._arch_params["bezier_start_x"],-.001)
                self.assertAlmostEqual(op._arch_params["bezier_end_x"],.0085)
                if cancel:
                    self.assertEqual(send("ESC"),{"CANCELLED"})
                    self.assertFalse(list(bpy.data.objects))
                else:
                    self.assertEqual(send("RET"),{"FINISHED"})
                    self.assertAlmostEqual(arch.controller_parameters(a)["bezier_end_x"],.0085)
                    self.assertEqual(len(bpy.data.objects),1)

    def test_native_geometry_and_scaling(self):
        self.assertIn(KIND,sem.IDS)
        p=recipes.normalize_parameters(KIND,dict(PARAMS,start_enabled=True,end_enabled=True))
        self.assertFalse(p["start_enabled"]);self.assertFalse(p["end_enabled"])
        shape=recipes.layout_recipe(KIND,p)[0].geometry
        self.assertEqual(len(shape.segments),1)
        span=shape.segments[0]
        self.close(span.p0,(0,0));self.close(span.p1,(.03,0))
        self.close(span.h0,(-.006,.018));self.close(span.h1,(.038,-.009))
        scaled=recipes.scale_length_parameters(KIND,p,2)
        self.assertAlmostEqual(scaled["bezier_start_x"],-.012)
        self.assertAlmostEqual(scaled["bezier_end_y"],-.018)
        self.assertAlmostEqual(scaled["width"],.06)
        self.assertEqual({d.field for d in placement.architectural_parameters(KIND,p)},{"width",*sem.BEZIER_KEYS})
    def test_mirrored_connected_edit_and_reopen(self):
        matrix=Matrix.Translation((.05,.02,0))@Matrix.Rotation(.6,4,'Z')@Matrix.Diagonal((-1,1,1,1))
        a=self.part(KIND,PARAMS,matrix)
        end=library.object_endpoint_world(a,1)
        b=self.part("LINE_PROFILE",{"width":.01},Matrix.Translation(end))
        junctions.connect_chain([a,b]);b.select_set(False);a.select_set(True);bpy.context.view_layer.objects.active=a
        start=library.object_endpoint_world(a,0).copy()
        neighbor_end=library.object_endpoint_world(b,1).copy()
        tool=mod("bezier_handle_tools")
        tool.set_handle_offset(a,"start",(.014,-.02),bpy.context)
        tool.set_handle_offset(a,"end",(0,0),bpy.context)
        bpy.context.view_layer.update()
        self.close(library.object_endpoint_world(a,0),start)
        self.close(library.object_endpoint_world(a,1),end)
        self.close(library.object_endpoint_world(b,0),end)
        self.close(library.object_endpoint_world(b,1),neighbor_end)
        self.assertEqual(junctions.endpoint_id(a,1),junctions.endpoint_id(b,0))
        points=a.data.splines[0].bezier_points
        self.assertEqual(len(points),2)
        self.close(points[0].handle_right,(.014,-.02,0))
        self.close(points[1].handle_left,points[1].co)
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Free Bezier"),{'FINISHED'})
        for data in (a.data,bpy.context.scene.cpc_settings.active_profile.data):
            self.assertEqual((data.resolution_u,data.splines[0].resolution_u,data.render_resolution_u),(32,32,32))
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        loaded=next(p for p in operators._active_builder_parts(bpy.context.scene,bpy.context.scene.cpc_settings) if p.get("cpc_arch_component_id")==KIND)
        self.assertIsNotNone(tool.target(loaded))
        self.assertTrue(bpy.ops.cpc.edit_bezier_handles.poll())
        p=arch.controller_parameters(loaded)
        self.assertAlmostEqual(p["bezier_start_x"],.014)
        self.assertAlmostEqual(p["bezier_start_y"],-.02)
        self.assertEqual(p["bezier_end_x"],0)
        self.assertEqual(p["bezier_end_y"],0)
    def test_palette_search_and_trim(self):
        palette=mod("component_palette")
        self.assertIn(KIND,{e[1] for e in palette.VISIBLE_CATALOGUE})
        self.assertTrue(palette.asset_path(KIND).is_file())
        self.assertIsNotNone(palette._previews.get(KIND))
        if not bpy.app.background:self.assertGreater(palette.icon_id(KIND),0)
        declared=[]
        layout=SimpleNamespace(operator_context=None,operator=lambda op,**kw:declared.append(op),menu=lambda *a,**kw:None)
        for callback in bpy.types.VIEW3D_MT_object.draw._draw_funcs:
            if callback.__module__==ROOT.name+".bezier_handle_tools":
                callback(SimpleNamespace(layout=layout),bpy.context)
        self.assertIn("cpc.edit_bezier_handles",declared)
        a=self.part(KIND,PARAMS,Matrix.Identity(4))
        tools=mod("parametric_point_tools")
        plan=tools.plan(bpy.context,a,0,.18,"TRIM")
        self.assertEqual(plan.trimmed_end,0)
        tools.apply_plan(bpy.context,a,plan)
        self.assertEqual(a.get("cpc_arch_component_id"),KIND)
        self.close(library.object_endpoint_world(a,0),plan.point)
        self.close(library.object_endpoint_world(a,1),(.03,0,0))
    def test_exact_split(self):
        a=self.part(KIND,PARAMS,Matrix.Identity(4))
        tools=mod("parametric_point_tools");t=.37
        def sample(points,u):
            return (1-u)**3*points[0]+3*(1-u)**2*u*points[1]+3*(1-u)*u*u*points[2]+u**3*points[3]
        def controls(obj):
            x,y=obj.data.splines[0].bezier_points
            return [obj.matrix_world@q for q in (x.co,x.handle_right,y.handle_left,y.co)]
        original=controls(a)
        plan=tools.plan(bpy.context,a,0,t,"SPLIT")
        tools.apply_plan(bpy.context,a,plan)
        parts=operators._active_builder_parts(bpy.context.scene,bpy.context.scene.cpc_settings)
        self.assertEqual(len(parts),2)
        self.assertTrue(all(p.get("cpc_arch_component_id")==KIND for p in parts))
        for i in range(11):
            u=i/10
            self.close(sample(controls(parts[0]),u),sample(original,t*u))
            self.close(sample(controls(parts[1]),u),sample(original,t+(1-t)*u))
        self.assertTrue(junctions.endpoint_id(parts[0],1))
        self.assertEqual(junctions.endpoint_id(parts[0],1),junctions.endpoint_id(parts[1],0))
if __name__=="__main__":
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(FreeBezier))
    pkg.unregister()
    if not result.wasSuccessful():raise SystemExit(1)
