"""Hidden size reference and profile fit tests, real Blender curves and meshes."""
import importlib
import math
import unittest
import sys
from pathlib import Path
import bpy
from mathutils import Matrix, Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
pkg=importlib.import_module(ROOT.name)
pkg.register()
geometry,library,primitives,profile_transforms,user_profiles,properties,size_tools,junctions,architectural_components,viewport_semantics=(importlib.import_module(ROOT.name+"."+n) for n in
    ("geometry","library","primitives","profile_transforms","user_profiles","properties","size_tools","junctions","architectural_components","viewport_semantics"))


class Sizes(unittest.TestCase):
    def setUp(self):
        for obj in list(bpy.data.objects):
            bpy.data.objects.remove(obj,do_unlink=True)
        self.ctx=bpy.context
        self.settings=self.ctx.scene.cpc_settings
        self.settings.ui_tab='BUILD'
        self.settings.build_session_id="g8-test"
        self.settings.editing_profile_id=""
        self.settings.preserve_bezier=True
        self.ctx.scene.unit_settings.system='NONE'
        self.ctx.scene.unit_settings.scale_length=1.
        self.coll=library.ensure_builder_collection(self.ctx.scene)

    def select(self,*objects,active=None):
        for obj in list(self.ctx.selected_objects): obj.select_set(False)
        for obj in objects: obj.select_set(True)
        self.ctx.view_layer.objects.active=active or objects[-1]

    def close(self,actual,expected):
        for a,b in zip(actual,expected): self.assertAlmostEqual(a,b,places=6)

    def test_recipe_scale_roundoff(self):
        pt=profile_transforms
        pose=Matrix.Translation((.025,.016,0)) @ Matrix.Rotation(.64,4,'Z')
        for scale in (.9999867, .75):
            original=pose @ Matrix.Diagonal((-scale,scale,1.,1.))
            data=pt.matrix_to_data(original)
            record=pt.normalize_recipe_records([dict(matrix_world=data)],Matrix.Identity(4))[0]
            expected=pose @ Matrix.Diagonal((-1.,1.,1.,1.)) if scale>.99 else original
            for item in (record,dict(matrix_profile=data)):
                result=pt.recipe_record_world_matrix(item,Matrix.Identity(4))
                self.assertLess(pt.matrix_max_abs_error(result,expected),1e-6)

    def rectangle(self,size,swap=False):
        self.assertIn("paste_polygon_size",dir(bpy.ops.cpc))
        self.assertEqual(bpy.ops.cpc.paste_polygon_size(size=size,swap_xy=swap),{'FINISHED'})
        return self.ctx.object

    def profile(self):
        obj=geometry.create_profile_curve("Profile",[[Vector((0,0,0)),Vector((.01,0,0)),Vector((.01,.01,0))]],Vector((0,0,0)),self.coll)
        self.select(obj)
        self.ctx.view_layer.update()
        return obj

    def bounds(self,obj):
        points=[obj.matrix_world@p.co.to_3d() for s in obj.data.splines for p in s.points]
        return tuple(min(p[i] for p in points) for i in (0,1)),tuple(max(p[i] for p in points) for i in (0,1))

    def fit(self,**kwargs):
        self.assertIn("fit_profile_size",dir(bpy.ops.cpc))
        r=bpy.ops.cpc.fit_profile_size(**kwargs)
        self.ctx.view_layer.update()
        return r

    def part(self, x=0, y=0, angle=0, width=.01):
        obj=primitives.create_object("LINE",width,width)
        self.coll.objects.link(obj)
        obj["cpc_part"]=True
        obj["cpc_build_session_id"]="g8-test"
        obj["cpc_seq"]=len(self.coll.objects)
        obj.matrix_world=Matrix.Translation((x,y,0)) @ Matrix.Rotation(angle,4,'Z')
        self.ctx.view_layer.update()
        return obj

    def test_fit_selected_connected_components_preserves_editable_dimensions(self):
        a,b=self.part(),self.part(.01,0,math.pi/2)
        junctions.connect_chain([a,b])
        link=junctions.endpoint_id(a,1)
        self.select(a,b)
        self.assertEqual(self.fit(size="40mm x 20mm"),{'FINISHED'})
        self.close(library.object_endpoint_world(a,0),(.01,0,0))
        self.close(library.object_endpoint_world(a,1),(.03,0,0))
        self.close(library.object_endpoint_world(b,0),(.03,0,0))
        self.close(library.object_endpoint_world(b,1),(.03,.02,0))
        for obj in a,b:
            self.assertAlmostEqual(obj.cpc_param_width,.02)
            self.close(obj.scale,(1,1,1))
            self.assertIsNotNone(viewport_semantics.capture_edit_state(obj,"part_size"))
        self.assertEqual(junctions.endpoint_id(a,1),link)
        self.assertEqual(junctions.endpoint_id(b,0),link)
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Fitted"),{'FINISHED'})
        lo,hi=size_tools.profile_bounds(self.settings.active_profile)
        # Committed profiles use their first endpoint as local origin.
        self.close(hi-lo,(.02,.02,0))

    def test_fit_current_build_with_only_rectangle_selected(self):
        a,b=self.part(),self.part(.01,0,math.pi/2)
        junctions.connect_chain([a,b])
        ref=self.rectangle("40mm x 20mm")
        ref.location=(.03,.04,0);self.ctx.view_layer.update()
        self.assertEqual(self.fit(mode="MOVE",target="REFERENCE"),{'FINISHED'})
        self.close(library.object_endpoint_world(a,0),(.045,.045,0))
        self.close(library.object_endpoint_world(b,1),(.055,.055,0))
        self.assertAlmostEqual(a.cpc_param_width,.01)

    def test_packed_component_selection_expands_and_resizes_recipe(self):
        params={"width":.04,"height":.01}
        proxy,parts,_,_=architectural_components.create_preview(self.ctx,"V_GROOVE",params)
        bpy.data.objects.remove(proxy,do_unlink=True)
        for i,p in enumerate(parts):
            p["cpc_preview"]=False;p["cpc_build_session_id"]="g8-test";p["cpc_seq"]=i+1
        junctions.connect_chain(parts)
        architectural_components.initialise_instance(parts,"V_GROOVE",params)
        self.ctx.view_layer.update()
        self.select(parts[-1])
        self.assertEqual(self.fit(size="80mm x 20mm"),{'FINISHED'})
        self.assertAlmostEqual(parts[0].cpc_arch_width,.08)
        self.assertAlmostEqual(parts[0].cpc_arch_height,.02)
        for a,b in zip(parts,parts[1:]):
            self.close(library.object_endpoint_world(a,1),library.object_endpoint_world(b,0))
        lo,hi=size_tools._group_bounds(parts)
        self.close(lo,(0,0,0));self.close(hi,(.08,.02,0))
        for part in parts:
            self.close(part.scale,(1,1,1))
            self.assertIsNotNone(viewport_semantics.capture_edit_state(part,"part_size"))

    def test_packed_custom_fillet_angle_preserved_after_fit(self):
        params={"width":.03,"start_enabled":True,"end_enabled":True,
                "fillet_a":.005,"fillet_b":.01,"equal_fillets":False,
                "start_direction":"CUSTOM","start_angle":math.pi/2,
                "end_direction":"CUSTOM","end_angle":-math.pi/2}
        proxy,parts,_,_=architectural_components.create_preview(self.ctx,"LINE_PROFILE",params)
        bpy.data.objects.remove(proxy,do_unlink=True)
        for i,p in enumerate(parts):
            p["cpc_preview"]=False;p["cpc_build_session_id"]="g8-test";p["cpc_seq"]=i+1
        junctions.connect_chain(parts)
        architectural_components.initialise_instance(parts,"LINE_PROFILE",params)
        self.ctx.view_layer.update()
        self.select(parts[0])
        lo,hi=size_tools._group_bounds(parts)
        self.assertEqual(self.fit(size=f"{2*(hi.x-lo.x):.9f}m x {2*(hi.y-lo.y):.9f}m"),{'FINISHED'})
        self.assertAlmostEqual(parts[0].cpc_arch_width,.06)
        self.assertAlmostEqual(parts[0].cpc_arch_fillet_a,.01)
        self.assertAlmostEqual(parts[0].cpc_arch_fillet_b,.02)
        self.assertAlmostEqual(parts[0].cpc_arch_start_angle,math.pi/2)
        self.assertAlmostEqual(parts[0].cpc_arch_end_angle,-math.pi/2)

    def test_custom_bezier_part_fits_without_raw_object_scale(self):
        a=self.part();a["cpc_custom_bezier"]=True;a["cpc_parametric"]=False
        self.select(a)
        self.assertEqual(self.fit(size="20mm x 10mm"),{'FINISHED'})
        self.close(library.object_endpoint_world(a,0),(0,.005,0))
        self.close(library.object_endpoint_world(a,1),(.02,.005,0))
        self.close(a.scale,(1,1,1))

    def test_dimension_limit_rolls_back_group(self):
        a=self.part();self.select(a)
        before=a.matrix_world.copy()
        with self.assertRaisesRegex(RuntimeError,"dimension limits"):
            self.fit(size="0.00001mm x 1mm")
        self.assertEqual(a.matrix_world,before)
        self.close(library.object_endpoint_world(a,1),(.01,0,0))
        self.assertAlmostEqual(a.cpc_param_width,.01)

    def test_fit_partial_chain_refuses_external_link(self):
        a,b=self.part(),self.part(.01,0)
        junctions.connect_chain([a,b]);self.select(a)
        before=b.matrix_world.copy()
        with self.assertRaisesRegex(RuntimeError,"Detach|select"):
            self.fit(size="40mm x 20mm")
        self.assertEqual(b.matrix_world,before)
        self.assertAlmostEqual(a.cpc_param_width,.01)

    def test_fit_command_poll_without_selection(self):
        # A restrictive selection poll previously hid the operator and silently
        # dropped its key binding before the target could be chosen.
        self.assertEqual(list(self.ctx.selected_objects), [])
        self.assertTrue(bpy.ops.cpc.fit_profile_size.poll())

    def test_object_menu_exposes_both_commands(self):
        # F3 searches menu entries, not all registered operators. Follow the
        # actual appended callback and submenu draw using a layout recorder.
        from types import SimpleNamespace
        class Recorder:
            def __init__(self):
                self.menus=[];self.operators=[]
            def menu(self, name, **kwargs): self.menus.append(name)
            def operator(self, name, **kwargs): self.operators.append(name)
            def separator(self): pass
        recorder=Recorder()
        callbacks=getattr(bpy.types.VIEW3D_MT_object.draw,"_draw_funcs",())
        for callback in callbacks:
            if callback.__module__==size_tools.__name__:
                callback(SimpleNamespace(layout=recorder), self.ctx)
        self.assertEqual(len(recorder.menus),1, "CPC submenu missing from Object menu")
        menu=getattr(bpy.types,recorder.menus[0])
        menu.draw(SimpleNamespace(layout=recorder),self.ctx)
        self.assertEqual(set(recorder.operators), {"cpc.paste_polygon_size","cpc.fit_profile_size"})
        self.assertEqual(recorder.operator_context, "INVOKE_DEFAULT")

    def test_explicit_profile_with_only_rectangle_selected(self):
        profile=self.profile()
        ref=self.rectangle("40mm x 20mm")
        self.assertEqual(list(self.ctx.selected_objects),[ref])
        self.assertIn("profile_name", bpy.ops.cpc.fit_profile_size.get_rna_type().properties.keys())
        self.assertEqual(self.fit(profile_name=profile.name,mode="FIT",target="REFERENCE"),{'FINISHED'})
        lo,hi=self.bounds(profile)
        self.close(lo,(.01,0));self.close(hi,(.03,.02))

    def test_size_shortcuts_registered_with_priority(self):
        km=self.ctx.window_manager.keyconfigs.addon.keymaps.get("Object Mode")
        keys=list(km.keymap_items)
        expected={"cpc.paste_polygon_size":"P","cpc.fit_profile_size":"F"}
        for op,key in expected.items():
            matches=[item for item in keys if item.idname==op]
            self.assertEqual(len(matches),1)
            item=matches[0]
            self.assertEqual((item.type,item.value,item.shift,item.alt,item.ctrl),(key,"PRESS",True,True,False))
        self.assertEqual({item.idname for item in keys[:2]},set(expected),
                         "Size key bindings should take precedence in Object Mode")

    def test_reference_polygon_swap_and_scale_length(self):
        self.ctx.scene.unit_settings.system='METRIC'
        self.ctx.scene.unit_settings.scale_length=.01
        obj=self.rectangle("Size: 5/8″ x 13/16″.",True)
        self.assertEqual(len(obj.data.polygons),1)
        self.assertEqual(len(obj.data.vertices),4)
        coords=[tuple(v.co) for v in obj.data.vertices]
        self.close(coords[0],(0,0,0))
        self.close(coords[2],(2.06375,1.5875,0))
        self.assertTrue(obj.hide_render)

    def test_uniform_fit_inside_pasted_size_centers_profile(self):
        profile=self.profile()
        self.assertEqual(self.fit(size="40mm x 20mm",mode="FIT",target="PASTED"),{'FINISHED'})
        lo,hi=self.bounds(profile)
        self.close(lo,(.01,0)); self.close(hi,(.03,.02))
        state=profile_transforms.profile_placement_state(profile)
        self.assertAlmostEqual(state["uniform_scale"],2.)

    def test_move_only_centers_in_moved_reference_without_scaling(self):
        profile=self.profile()
        ref=self.rectangle("40mm x 20mm")
        ref.location=(.03,.04,0)
        self.ctx.view_layer.update()
        self.select(profile,ref,active=ref)
        self.assertEqual(self.fit(mode="MOVE",target="REFERENCE"),{'FINISHED'})
        lo,hi=self.bounds(profile)
        self.close(lo,(.045,.045)); self.close(hi,(.055,.055))
        self.assertAlmostEqual(profile_transforms.profile_placement_state(profile)["uniform_scale"],1)

    def test_bezier_extrema_not_handle_bounds(self):
        d=bpy.data.curves.new("Arc","CURVE"); d.dimensions="2D"
        s=d.splines.new("BEZIER");s.bezier_points.add(1)
        a,b=s.bezier_points
        for bp in (a,b): bp.handle_left_type=bp.handle_right_type="FREE"
        a.co=(0,0,0);a.handle_left=(-1,0,0);a.handle_right=(0,2,0)
        b.co=(1,0,0);b.handle_left=(1,2,0);b.handle_right=(2,0,0)
        profile=bpy.data.objects.new("Arc",d);self.coll.objects.link(profile);profile["cpc_profile"]=True
        self.select(profile)
        self.ctx.view_layer.update()
        self.assertEqual(self.fit(size="2m x 1.5m",mode="FIT",target="PASTED"),{'FINISHED'})
        self.assertAlmostEqual(profile_transforms.profile_placement_state(profile)["uniform_scale"],1)
        self.close(a.co,(.5,0,0));self.close(b.co,(1.5,0,0))

    def test_shrink_after_rotation_flip_and_offset(self):
        profile=self.profile()
        properties.set_profile_placement_state(self.settings,self.ctx,profile,
            rotation=math.pi/2,flip_x=True,offset_x=.2,offset_y=-.3,uniform_scale=3)
        self.assertEqual(self.fit(size="20mm x 10mm",mode="FIT",target="PASTED"),{'FINISHED'})
        lo,hi=self.bounds(profile)
        self.close(lo,(.005,0));self.close(hi,(.015,.01))
        state=profile_transforms.profile_placement_state(profile)
        self.assertTrue(state["flip_x"])
        self.assertAlmostEqual(state["rotation"],math.pi/2)
        self.assertAlmostEqual(state["uniform_scale"],1.,places=5)

    def test_reject_rotated_reference(self):
        profile=self.profile()
        ref=self.rectangle("40mm x 20mm")
        ref.rotation_euler.z=math.pi/4
        self.ctx.view_layer.update()
        self.select(profile,ref)
        with self.assertRaisesRegex(ValueError,"aligned"):
            size_tools.reference_bounds(ref)
        self.close(self.bounds(profile)[0],(0,0))

    def test_move_only_larger_profile(self):
        profile=self.profile()
        self.assertEqual(self.fit(size="2mm x 4mm",mode="MOVE",target="PASTED"),{'FINISHED'})
        lo,hi=self.bounds(profile)
        self.close(lo,(-.004,-.003));self.close(hi,(.006,.007))
        self.assertAlmostEqual(profile_transforms.profile_placement_state(profile)["uniform_scale"],1.)

    def test_parametric_recipe_survives_fit_and_recommit(self):
        a=primitives.create_object("LINE",.01,.01);self.coll.objects.link(a)
        a["cpc_part"]=True;a["cpc_build_session_id"]="g8-test";a["cpc_seq"]=1
        self.select(a);self.ctx.view_layer.update()
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Recipe"),{'FINISHED'})
        p=self.settings.active_profile
        original=p["cpc_recipe_json"]
        self.assertEqual(self.fit(size="20mm x 10mm",mode="FIT",target="PASTED"),{'FINISHED'})
        self.assertEqual(p["cpc_recipe_json"],original)
        self.assertEqual(p["cpc_recipe_geometry_hash"],user_profiles.curve_authority_hash(p))
        first=profile_transforms.profile_placement_state(p)
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        self.assertEqual(bpy.ops.cpc.commit_profile(),{'FINISHED'})
        self.assertEqual(self.settings.active_profile,p)
        self.assertEqual(profile_transforms.profile_placement_state(p),first)


result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Sizes))
pkg.unregister()
if not result.wasSuccessful(): raise SystemExit(1)
