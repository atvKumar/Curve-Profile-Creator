"""Native conversion: analytic, fallback, graph, and commit integration."""
import importlib, math, sys, unittest
from pathlib import Path
from types import SimpleNamespace
import bpy
from mathutils import Matrix,Vector
ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
pkg=importlib.import_module(ROOT.name); pkg.register()
r=pkg.curve_conversion.recognition
cc=pkg.curve_conversion
library,junctions,operators,pg=(importlib.import_module(ROOT.name+"."+name) for name in ("library","junctions","operators","primitive_geometry"))

def make_curve(spans,cyclic=False,name="Input"):
    data=bpy.data.curves.new(name,'CURVE'); data.dimensions='3D'
    sp=data.splines.new('BEZIER')
    n=len(spans)+(not cyclic)
    sp.bezier_points.add(n-1)
    for i,b in enumerate(sp.bezier_points):
        p=spans[i].p0 if i<len(spans) else spans[-1].p1
        b.handle_left_type=b.handle_right_type='FREE'
        b.co=(*p,0)
        b.handle_left=(*(spans[i-1].h1 if i or cyclic else p),0)
        b.handle_right=(*(spans[i].h0 if i<len(spans) else p),0)
    sp.use_cyclic_u=cyclic
    obj=bpy.data.objects.new(name,data); bpy.context.collection.objects.link(obj)
    obj.select_set(True); bpy.context.view_layer.objects.active=obj
    bpy.context.view_layer.update()
    return obj

class Conversion(unittest.TestCase):
    def setUp(self):
        bpy.ops.object.select_all(action='DESELECT')
        for o in list(bpy.data.objects):
            bpy.data.objects.remove(o,do_unlink=True)
        s=bpy.context.scene.cpc_settings
        s.build_session_id=""; s.editing_profile_id=""; s.preserve_bezier=True
        s.merge_tolerance=.0005
    def convert(self,objects,**kw):
        return cc.convert(bpy.context,objects,.00002,**kw)
    def test_line_arc_and_reflected_torus(self):
        a=pg.cubic_ellipse_arc((.02,.01),.01,.01,-math.pi/2,0)
        half=[pg.cubic_ellipse_arc((.02,.01),.01,.01,0,math.pi/2),
              pg.cubic_ellipse_arc((.02,.01),.01,.01,math.pi/2,math.pi)]
        obj=make_curve([r.line_span((0,0),a.p0),a,*half])
        obj.matrix_world=Matrix.Translation(Vector((.1,.2,.03)))@Matrix.Rotation(.35,4,'Z')
        bpy.context.view_layer.update()
        parts,pieces,closed=self.convert([obj])
        self.assertFalse(closed)
        self.assertEqual([p.kind for p in pieces],["LINE_PROFILE","TORUS_PROFILE"])
        self.assertEqual(pieces[-1].reflect,-1.)
        self.assertTrue(obj.hide_get())
        self.assertTrue(all(p.get("cpc_arch_component") for p in parts))
        self.assertEqual(junctions.endpoint_id(parts[0],1),junctions.endpoint_id(parts[1],0))
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Converted"),{'FINISHED'})
        profile=bpy.context.scene.cpc_settings.active_profile
        self.assertTrue(profile.get("cpc_recipe_json"))
        self.assertEqual(len(profile.data.splines),1)
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        restored=operators._active_builder_parts(bpy.context.scene,bpy.context.scene.cpc_settings)
        self.assertEqual(len(restored),2)
        self.assertEqual(restored[-1]["cpc_arch_component_id"],"TORUS_PROFILE")
        self.assertAlmostEqual(restored[-1].cpc_arch_arc_depth,pieces[-1].depth,places=6)
        self.assertLess(restored[-1].matrix_world.to_3x3().determinant(),0)
    def test_open_line_convex_concave_fallback(self):
        a=pg.cubic_ellipse_arc((.02,.01),.01,.01,-math.pi/2,0)
        b=pg.cubic_ellipse_arc((.04,.01),.01,.01,math.pi,math.pi/2)
        c=r.CubicSegment(b.p1,(.05,.02),(.04,.04),(.06,.03))
        obj=make_curve([r.line_span((0,0),a.p0),a,b,c])
        _,pieces,_=self.convert([obj],hide_source=False)
        self.assertEqual([p.kind for p in pieces],["LINE_PROFILE","CAVETTO_PROFILE","OVOLO_PROFILE","CUSTOM"])
        self.assertFalse(obj.hide_get())
    def test_closed_and_reversed_chain(self):
        a,b,c,d=(0,0),(.03,0),(.03,.02),(0,.02)
        x=make_curve([r.line_span(a,b),r.line_span(b,c)])
        y=make_curve([r.line_span(a,d),r.line_span(d,c)])
        parts,pieces,closed=self.convert([x,y])
        self.assertTrue(closed); self.assertEqual(len(parts),4)
        self.assertEqual(junctions.endpoint_id(parts[-1],1),junctions.endpoint_id(parts[0],0))
        self.assertEqual(bpy.ops.cpc.commit_profile(profile_name="Closed"),{'FINISHED'})
        profile=bpy.context.scene.cpc_settings.active_profile
        sp=profile.data.splines[0]; self.assertLess((sp.bezier_points[0].co-sp.bezier_points[-1].co).length,1e-6)
    def test_reject_disconnected_without_writes(self):
        x=make_curve([r.line_span((0,0),(.01,0))])
        y=make_curve([r.line_span((0,.02),(.01,.02))])
        before=set(bpy.data.objects)
        with self.assertRaisesRegex(ValueError,"Disconnected"):
            self.convert([x,y])
        self.assertEqual(before,set(bpy.data.objects)); self.assertFalse(x.hide_get())
    def test_sampled_arc(self):
        coords=[(.02*math.cos(i*math.pi/180),.02*math.sin(i*math.pi/180)) for i in range(0,91,3)]
        data=bpy.data.curves.new("Poly",'CURVE'); sp=data.splines.new('POLY');sp.points.add(len(coords)-1)
        for pt,p in zip(sp.points,coords): pt.co=(*p,0,1)
        obj=bpy.data.objects.new("Poly",data); bpy.context.collection.objects.link(obj)
        obj.select_set(True);bpy.context.view_layer.update()
        _,pieces,_=self.convert([obj])
        self.assertEqual(len(pieces),1);self.assertEqual(pieces[0].kind,"CAVETTO_PROFILE")
    def test_search_menu_registration(self):
        # F3 traverses Blender's registered menus; operator registration alone
        # is insufficient. Execute the real extension menu callbacks with a
        # recorder at the UI layout boundary (background Blender has no UI).
        declared=[]
        layout=SimpleNamespace(operator_context=None,
            operator=lambda op, **kwargs: declared.append(op),
            menu=lambda *args, **kwargs: None)
        callbacks=bpy.types.VIEW3D_MT_object.draw._draw_funcs
        for draw in callbacks:
            if draw.__module__.startswith(ROOT.name+"."):
                draw(SimpleNamespace(layout=layout),bpy.context)
        self.assertIn("cpc.convert_curve_to_profile",declared)
    def test_search_available_without_source_selection(self):
        self.assertFalse(bpy.context.selected_objects)
        self.assertTrue(bpy.ops.cpc.convert_curve_to_profile.poll())
        before=set(bpy.data.objects)
        with self.assertRaisesRegex(RuntimeError,"Select ordinary native curve"):
            bpy.ops.cpc.convert_curve_to_profile()
        self.assertEqual(set(bpy.data.objects),before)
    def test_operator_and_exact_freeform(self):
        s=r.CubicSegment((0,0),(.012,.003),(.001,.032),(.03,.04))
        obj=make_curve([s])
        self.assertTrue(bpy.ops.cpc.convert_curve_to_profile.poll())
        self.assertEqual(bpy.ops.cpc.convert_curve_to_profile(hide_source=False),{'FINISHED'})
        part=operators._active_builder_parts(bpy.context.scene,bpy.context.scene.cpc_settings)[0]
        self.assertTrue(part.get("cpc_custom_bezier"))
        bp=part.data.splines[0].bezier_points
        for actual,expected in ((bp[0].handle_right,s.h0),(bp[1].handle_left,s.h1)):
            self.assertLess((part.matrix_world@actual-Vector((*expected,0))).length,1e-7)
        self.assertFalse(obj.hide_get())
    def test_nonplanar_rejected(self):
        obj=make_curve([r.line_span((0,0),(.01,0))])
        obj.rotation_euler.y=.5
        bpy.context.view_layer.update()
        with self.assertRaisesRegex(ValueError,"world XY"):
            self.convert([obj])
        self.assertFalse(obj.hide_get())
    def test_existing_build_untouched(self):
        x=make_curve([r.line_span((0,0),(.01,0))])
        self.convert([x])
        y=make_curve([r.line_span((0,.02),(.01,.02))])
        with self.assertRaisesRegex(ValueError,"current CPC build"): self.convert([y])

if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(Conversion)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    pkg.unregister()
    if not result.wasSuccessful(): sys.exit(1)
