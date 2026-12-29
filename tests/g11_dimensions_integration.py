"""Read-only component dimensions in the native Blender runtime."""
import importlib
import math
import sys
import unittest
from pathlib import Path

import bpy
from mathutils import Matrix, Vector

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT.parent))
pkg=importlib.import_module(ROOT.name);pkg.register()
architecture,library,operators=(importlib.import_module(ROOT.name+"."+n) for n in
    ("architectural_components","library","operators"))

class Dimensions(unittest.TestCase):
    def setUp(self):
        for obj in list(bpy.data.objects):bpy.data.objects.remove(obj,do_unlink=True)
        self.ctx=bpy.context
        self.settings=self.ctx.scene.cpc_settings
        self.settings.build_session_id="g11"
        self.settings.editing_profile_id=""
        self.ctx.scene.unit_settings.system='METRIC'
        self.ctx.scene.unit_settings.scale_length=1.
        if hasattr(self.settings,'measure_angle_mode'):self.settings.measure_angle_mode='INCLUDED'
    def dimension_module(self):
        self.assertIn("measure_dimensions",self.settings.bl_rna.properties.keys(),
                      "Measurement mode has not been implemented")
        return importlib.import_module(ROOT.name+".dimension_tools")
    def part(self,kind,params):
        proxy,parts,_,_=architecture.create_preview(self.ctx,kind,params)
        operators._remove_part_object(proxy)
        obj=parts[0];obj["cpc_preview"]=False;obj["cpc_build_session_id"]="g11"
        architecture.initialise_instance(parts,kind,params)
        obj.select_set(True);self.ctx.view_layer.objects.active=obj
        self.ctx.view_layer.update()
        return obj
    def test_line_length_includes_world_scale_and_chord_angle(self):
        obj=self.part("LINE_PROFILE",{"width":.04})
        obj.matrix_world=Matrix.Translation((1,2,0)) @ Matrix.Rotation(math.pi/3,4,'Z') @ Matrix.Diagonal((2.,2.,2.,1.))
        self.ctx.view_layer.update()
        d=self.dimension_module().measure_curve(obj)
        self.assertAlmostEqual(d.length,.08,places=6)
        self.assertAlmostEqual(d.width,.04,places=6)
        self.assertAlmostEqual(d.height,.04*math.sqrt(3),places=6)
        self.assertAlmostEqual(d.chord,.08,places=6)
        self.assertAlmostEqual(d.bearing,60,places=4)
        self.assertIsNone(d.arc)
    def test_semicircle_radius_sweep_depth_and_actual_spline_length(self):
        obj=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02,"arc_construction_mode":"ARC_DEPTH"})
        d=self.dimension_module().measure_curve(obj)
        self.assertAlmostEqual(d.length,.0628406679,places=7) # two standard quarter Bézier curves, not chord length
        self.assertAlmostEqual(d.width,.04,places=6)
        self.assertAlmostEqual(d.height,.02,places=6)
        self.assertAlmostEqual(d.chord,.04,places=6)
        self.assertAlmostEqual(d.depth,.02,places=6)
        self.assertAlmostEqual(d.arc.radius,.02,places=6)
        self.assertAlmostEqual(d.arc.sweep,180.,places=5)
        self.assertAlmostEqual(d.arc.ideal_length,.0628318531,places=8)
    def test_filleted_core_arc_is_distinct_from_total_length(self):
        obj=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02,"arc_construction_mode":"ARC_DEPTH",
                                       "start_enabled":True,"fillet_a":.006,"end_enabled":True,"fillet_b":.004,"equal_fillets":False})
        d=self.dimension_module().measure_curve(obj)
        self.assertAlmostEqual(d.length,.0728406679,places=7)
        self.assertAlmostEqual(d.arc.radius,.02,places=6)
        self.assertAlmostEqual(d.arc.sweep,180.,places=5)
        self.assertAlmostEqual(d.arc.chord,.04,places=6)
        self.assertAlmostEqual(d.arc.depth,.02,places=6)
        self.assertTrue(d.arc.core_only)
        self.assertAlmostEqual(d.arc.length,.0628406679,places=7)
    def test_major_arc_preserves_sweep_under_reflection(self):
        # chord 20 mm, depth 20 mm => radius 12.5 mm, sweep 253.7398°.
        obj=self.part("TORUS_PROFILE",{"width":.02,"arc_depth":.02,"arc_construction_mode":"ARC_DEPTH"})
        obj.matrix_world=Matrix.Diagonal((-2.,2.,2.,1.))
        self.ctx.view_layer.update()
        d=self.dimension_module().measure_curve(obj)
        self.assertAlmostEqual(d.arc.radius,.025,places=6)
        self.assertAlmostEqual(d.arc.sweep,253.7397953,places=4)
        self.assertAlmostEqual(d.arc.depth,.04,places=6)
        self.assertAlmostEqual(d.arc.chord,.04,places=6)
    def test_quarter_round_and_live_geometry_change(self):
        obj=self.part("OVOLO_PROFILE",{"width":.02,"height":.02,"arc_construction_mode":"FULLNESS","shape_mode":"CIRCLE"})
        m=self.dimension_module()
        d=m.measure_curve(obj)
        self.assertAlmostEqual(d.arc.radius,.02,places=6)
        self.assertAlmostEqual(d.arc.sweep,90,places=5)
        self.assertAlmostEqual(d.length,.031420334,places=7)
        obj.cpc_arch_width=.04
        self.ctx.view_layer.update()
        changed=m.measure_curve(obj)
        self.assertAlmostEqual(changed.length,.0628406679,places=7)
        self.assertAlmostEqual(changed.arc.radius,.04,places=6)
    def test_measurement_values_do_not_change_when_switching_units(self):
        obj=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        m=self.dimension_module()
        self.settings.measure_units="MM"
        before=m.measure_curve(obj)
        self.assertTrue(any("Sweep  180.00°" in row for row in m.rows(self.ctx,obj,before)))
        self.settings.measure_units="FRACTION";self.settings.measure_denominator=11
        after=m.measure_curve(obj)
        self.assertEqual(before.length,after.length)
        self.assertTrue(any("″" in row for row in m.rows(self.ctx,obj,after)))
        self.assertEqual(m.format_value(.0254*(11+15.99/16),"ARCH",denominator=16),"1′ 0″")

    def test_curve_labels_prioritize_actual_length_and_omit_chord_depth_size(self):
        obj=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02,"arc_construction_mode":"ARC_DEPTH"})
        m=self.dimension_module()
        self.settings.measure_units="MM"
        d=m.measure_curve(obj)
        rows=m.rows(self.ctx,obj,d)
        self.assertIn("Spline length  62.84 mm",rows)
        self.assertFalse(any("Chord" in r or "Depth" in r or r.startswith("X  ") for r in rows))
        self.assertTrue(any("Radius" in r and "180.00°" in r for r in rows))
        self.assertIn("Length 62.84 mm",m.annotation_rows(self.ctx,obj,d))
        self.assertTrue(any("R 20.00 mm" in r and "180.00°" in r for r in m.annotation_rows(self.ctx,obj,d)))

    def test_line_labels_use_actual_length(self):
        obj=self.part("LINE_PROFILE",{"width":.04})
        m=self.dimension_module()
        self.settings.measure_units="MM"
        d=m.measure_curve(obj)
        self.assertIn("Length 40.00 mm",m.annotation_rows(self.ctx,obj,d))
        self.assertFalse(any(r.startswith("X  ") for r in m.rows(self.ctx,obj,d)))
        self.settings.measure_show_size=True
        self.assertTrue(any("W 40.00 mm" in r and "H 0.00 mm" in r for r in m.annotation_rows(self.ctx,obj,d)))
        self.settings.measure_show_size=False

    def test_optional_size_and_internal_fillet_junctions(self):
        obj=self.part("OVOLO_PROFILE",{"width":.02,"height":.02,"arc_construction_mode":"FULLNESS",
                    "shape_mode":"CIRCLE","start_enabled":True,"end_enabled":True,
                    "start_direction":"CUSTOM","start_angle":-3*math.pi/4,
                    "end_direction":"CUSTOM","end_angle":math.pi/2})
        m=self.dimension_module()
        self.settings.measure_units="MM"
        self.assertIn("measure_show_size",self.settings.bl_rna.properties.keys())
        self.assertIn("measure_show_junctions",self.settings.bl_rna.properties.keys())
        self.settings.measure_show_size=False;self.settings.measure_show_junctions=False
        d=m.measure_curve(obj)
        self.assertFalse(any("fillet" in row.lower() or row.startswith("W ") for row in m.annotation_rows(self.ctx,obj,d)))
        self.settings.measure_show_size=True;self.settings.measure_show_junctions=True
        if hasattr(self.settings,"measure_angle_mode"):self.settings.measure_angle_mode="TURN"
        labels=m.annotation_rows(self.ctx,obj,d)
        self.assertTrue(any(row.startswith("W ") and "H " in row for row in labels))
        angles=dict(m.junction_angles(self.ctx,obj))
        self.assertAlmostEqual(angles["Start fillet"],45.,places=3)
        self.assertAlmostEqual(angles["End fillet"],0.,places=3)
        self.assertTrue(any("Start fillet" in row and "45.00°" in row for row in labels))
        guides=m.junction_geometry(self.ctx,obj)
        self.assertEqual(len(guides),2)
        g=next(g for g in guides if g.label=="Start fillet")
        self.assertAlmostEqual(g.degrees,45.,places=3)
        self.assertAlmostEqual((g.incoming-g.outgoing).length,2*math.sin(math.pi/8),places=5)
        pts=obj.data.splines[0].bezier_points
        self.assertLess((g.point-obj.matrix_world@pts[1].co).length,1e-7)
        basic=m.annotation_rows(self.ctx,obj,d,include_optional=False)
        self.assertFalse(any("fillet" in row.lower() or row.startswith("W ") for row in basic))
        self.settings.measure_show_size=False;self.settings.measure_show_junctions=False

    def test_attached_junction_angle_is_relative_and_smooth_is_zero(self):
        j=importlib.import_module(ROOT.name+".junctions")
        a=self.part("OVOLO_PROFILE",{"width":.02,"height":.02,"arc_construction_mode":"FULLNESS","shape_mode":"CIRCLE"})
        b=self.part("LINE_PROFILE",{"width":.01})
        c=self.part("LINE_PROFILE",{"width":.01})
        b.matrix_world=Matrix.Translation((-.01/math.sqrt(2),-.01/math.sqrt(2),0)) @ Matrix.Rotation(math.pi/4,4,'Z')
        c.matrix_world=Matrix.Translation((.02,.02,0)) @ Matrix.Rotation(math.pi/2,4,'Z')
        self.ctx.view_layer.update()
        j.connect_endpoints(b,1,a,0)
        j.connect_endpoints(a,1,c,0)
        m=self.dimension_module()
        angles=dict(m.junction_angles(self.ctx,a))
        self.assertAlmostEqual(angles["Start junction"],45.,places=3)
        self.assertAlmostEqual(angles["End junction"],0.,places=3)
        self.assertAlmostEqual(dict(m.junction_angles(self.ctx,b))["End junction"],45.,places=3)
        rigid=Matrix.Rotation(.87,4,'Z') @ Matrix.Diagonal((-1.,1.,1.,1.))
        self.settings.maintain_connected_parts=False
        for part in (a,b,c):part.matrix_world=rigid @ part.matrix_world
        self.ctx.view_layer.update()
        self.assertAlmostEqual(dict(m.junction_angles(self.ctx,a))["Start junction"],45.,places=3)
        self.assertAlmostEqual(dict(m.junction_angles(self.ctx,a))["End junction"],0.,places=3)
        self.settings.maintain_connected_parts=True
        # A disconnected part at the same location is not a junction.
        j.clear_object(b)
        self.assertNotIn("Start junction",dict(m.junction_angles(self.ctx,a)))

    def test_selected_summary_adds_actual_spline_lengths(self):
        m=self.dimension_module()
        for selected in self.ctx.selected_objects:selected.select_set(False)
        a=self.part("LINE_PROFILE",{"width":.04})
        b=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        c=self.part("LINE_PROFILE",{"width":.01});c.select_set(False)
        a.select_set(True);b.select_set(True)
        result=m.selection_summary(self.ctx)
        self.assertEqual(len(result.items),2)
        self.assertAlmostEqual(result.total,.1028406679,places=7)
        self.assertEqual(result.skipped,0)
        self.settings.measure_units="MM"
        rows=m.selection_rows(self.ctx,result)
        self.assertTrue(any("Total" in row and "102.84 mm" in row for row in rows))
        self.assertTrue(any("40.00 mm" in row for row in rows))
        self.assertTrue(any("62.84 mm" in row for row in rows))
        a.cpc_arch_width=.02
        self.ctx.view_layer.update()
        self.assertAlmostEqual(m.selection_summary(self.ctx).total,.0828406679,places=7)
        # Unsupported spline must not contribute a guessed length.
        curve=bpy.data.curves.new("Nurbs reference",'CURVE')
        curve.dimensions='3D';spline=curve.splines.new('NURBS');spline.points.add(3)
        bad=bpy.data.objects.new("Nurbs reference",curve);self.ctx.collection.objects.link(bad);bad.select_set(True)
        updated=m.selection_summary(self.ctx)
        self.assertEqual(updated.skipped,1)
        self.assertEqual(len(updated.items),2)
        self.assertAlmostEqual(updated.total,.0828406679,places=7)

    def test_connected_paths_include_neighbours_but_not_unattached_parts(self):
        junctions=importlib.import_module(ROOT.name+".junctions")
        a=self.part("LINE_PROFILE",{"width":.04})
        b=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        c=self.part("LINE_PROFILE",{"width":.02})
        b.matrix_world=Matrix.Translation((.04,0,0))
        c.matrix_world=Matrix.Translation((.08,0,0))
        self.ctx.view_layer.update()
        junctions.connect_endpoints(a,1,b,0)
        m=self.dimension_module()
        self.assertEqual(set(m.connected_parts(self.ctx,a)),{a,b})
        self.assertNotIn(c,m.connected_parts(self.ctx,a))
        path=m.world_paths(b)[0]
        self.assertGreater(len(path),5)
        self.assertAlmostEqual(path[0].x,.04,places=6)
        self.assertAlmostEqual(path[-1].x,.08,places=6)
        self.assertAlmostEqual(max(p.y for p in path),.02,places=6)
        junctions.clear_object(b)
        self.assertEqual(m.connected_parts(self.ctx,a),[a])

    def test_hosted_midpoint_branch_is_part_of_envelope(self):
        junctions=importlib.import_module(ROOT.name+".junctions")
        host=self.part("LINE_PROFILE",{"width":.04})
        guest=self.part("LINE_PROFILE",{"width":.02})
        guest.matrix_world=Matrix.Translation((.02,0,0)) @ Matrix.Rotation(math.pi/2,4,'Z')
        self.ctx.view_layer.update()
        junctions.set_hosted_attachment(guest,0,host)
        m=self.dimension_module()
        self.assertEqual(set(m.connected_parts(self.ctx,host)),{host,guest})
        self.assertEqual(set(m.connected_parts(self.ctx,guest)),{host,guest})
        self.assertAlmostEqual(dict(m.junction_angles(self.ctx,host))["Hosted junction"],90.,places=3)
        self.assertAlmostEqual(dict(m.junction_angles(self.ctx,guest))["Start hosted"],90.,places=3)
        guest.hide_set(True)
        self.assertEqual(m.connected_parts(self.ctx,host),[host])
        guest.hide_set(False)
        self.assertEqual(set(m.connected_parts(self.ctx,host)),{host,guest})

    def test_elliptical_and_nonuniform_scaled_arcs_do_not_claim_radius(self):
        obj=self.part("TORUS_PROFILE",{"width":.04,"height":.012,"shape_mode":"ELLIPSE",
                                       "arc_construction_mode":"FULLNESS","fullness":1.})
        self.assertIsNone(self.dimension_module().measure_curve(obj).arc)
        obj=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        obj.scale=(2,1,1);self.ctx.view_layer.update()
        d=self.dimension_module().measure_curve(obj)
        self.assertIsNone(d.arc);self.assertAlmostEqual(d.width,.08,places=6)
    def test_modified_authored_controls_do_not_report_stale_radius(self):
        obj=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        points=obj.data.splines[0].bezier_points
        points[1].handle_left_type='FREE'
        points[1].handle_left.x+=.002
        self.assertIsNone(self.dimension_module().measure_curve(obj).arc)
    def test_poly_cyclic_closed_length_and_bounds(self):
        c=bpy.data.curves.new("Square",'CURVE');c.dimensions='3D'
        s=c.splines.new('POLY');s.points.add(3)
        for p,v in zip(s.points,[(0,0,0,1),(.03,0,0,1),(.03,.04,0,1),(0,.04,0,1)]):p.co=v
        s.use_cyclic_u=True
        obj=bpy.data.objects.new("Square",c);self.ctx.collection.objects.link(obj)
        d=self.dimension_module().measure_curve(obj)
        self.assertAlmostEqual(d.length,.14,places=6)
        self.assertAlmostEqual(d.width,.03,places=6)
        self.assertAlmostEqual(d.height,.04,places=6)
        self.assertIsNone(d.chord)
    def test_units_custom_denominator_and_scene_scale(self):
        m=self.dimension_module()
        self.assertEqual(m.format_value(.0254*3/11,"FRACTION",denominator=11),'3/11″')
        self.assertEqual(m.format_value(.0254*3/11,"FRACTION",denominator=64,best_fraction=True),'3/11″')
        self.assertEqual(m.format_value(.0254*13.5,"ARCH",denominator=16),'1′ 1 1/2″')
        self.assertEqual(m.format_value(.0254*1.25,"INCH"),'1.250″')
        self.assertEqual(m.format_value(.0254,"MM"),'25.40 mm')
        self.settings.measure_units="MM"
        self.ctx.scene.unit_settings.scale_length=.01
        self.assertEqual(m.format_context(self.ctx,1.),'10.00 mm')
    def test_reproduced_ovolo_zero_height_and_radius_in_scaled_scene(self):
        # Reproduce screenshot: 30 mm arc with asymmetric extension and
        # reflected/rotated transform; small scene scale rounds W/L to 1/16
        # and H/R to zero even though authored geometry is nonzero.
        obj=self.part("OVOLO_PROFILE",{"width":.03,"height":.03,"arc_depth":.0062,
            "arc_construction_mode":"ARC_DEPTH","shape_mode":"CIRCLE",
            "start_enabled":True,"fillet_a":.03,"start_direction":"CUSTOM",
            "start_angle":math.radians(139.14)})
        self.settings.maintain_connected_parts=False
        obj.matrix_world=Matrix.Rotation(math.radians(-40.834),4,'Z') @ Matrix.Diagonal((-1.,1.,1.,1.))
        self.ctx.view_layer.update()
        m=self.dimension_module();d=m.measure_curve(obj)
        self.assertAlmostEqual(d.width,.05269821,places=6)
        self.assertAlmostEqual(d.height,.01967083,places=6)
        self.assertAlmostEqual(d.arc.radius,.02124516,places=6)
        self.ctx.scene.unit_settings.scale_length=.0254
        self.settings.measure_units='FRACTION';self.settings.measure_denominator=16
        self.settings.measure_fraction_mode='FIXED'
        self.assertEqual(m.format_context(self.ctx,d.width),'1/16″')
        self.assertEqual(m.format_context(self.ctx,d.height),'< 1/16″')
        self.assertEqual(m.format_context(self.ctx,d.arc.radius),'< 1/16″')
        self.settings.measure_units='MM'
        self.assertEqual(m.format_context(self.ctx,d.height),'0.50 mm')
        self.assertEqual(m.format_context(self.ctx,d.arc.radius),'0.54 mm')
        self.ctx.scene.unit_settings.scale_length=1e-6
        for mode in ('MM','CM','M','INCH','SCENE'):
            self.settings.measure_units=mode
            for val in (d.width,d.height,d.length,d.arc.radius):
                with self.subTest(mode=mode,val=val):
                    self.assertRegex(m.format_context(self.ctx,val),r'[1-9]')
        self.assertIs(m.measure_curve(obj),d)
        self.settings.maintain_connected_parts=True

    def test_display_precision_does_not_mislabel_nonzero_or_true_zero(self):
        m=self.dimension_module()
        for mode,zero in (('MM','0.00 mm'),('CM','0.000 cm'),('M','0.00000 m'),
                          ('INCH','0.000″'),('FRACTION','0″'),('ARCH','0″')):
            with self.subTest(mode=mode):
                self.assertEqual(m.format_value(0.,mode),zero)
                self.assertRegex(m.format_value(1e-10,mode),r'[1-9]')
        self.assertEqual(m.format_value(.0254/1000,'ARCH',denominator=11,best_fraction=True),'< 1/11″')
        self.assertEqual(m.format_value(.0254/1000,'FRACTION',denominator=16),'< 1/16″')

    def test_angle_display_modes_change_rays_and_labels(self):
        m=self.dimension_module();j=importlib.import_module(ROOT.name+".junctions")
        a=self.part("LINE_PROFILE",{"width":.02})
        b=self.part("LINE_PROFILE",{"width":.03})
        self.settings.maintain_connected_parts=False
        turn=math.radians(139.14)
        b.matrix_world=Matrix.Translation((.02,0,0)) @ Matrix.Rotation(turn,4,'Z')
        self.ctx.view_layer.update();j.connect_endpoints(a,1,b,0)
        self.assertIn('measure_angle_mode',self.settings.bl_rna.properties.keys())
        self.assertEqual(self.settings.measure_angle_mode,'INCLUDED')
        self.settings.measure_show_junctions=True
        d=m.measure_curve(a)
        for mode,expected in (('TURN',[139.14]),('INCLUDED',[40.86]),('BOTH',[40.86,139.14])):
            self.settings.measure_angle_mode=mode
            guides=m.junction_display_geometry(self.ctx,a)
            self.assertEqual(len(guides),len(expected))
            rows=m.annotation_rows(self.ctx,a,d)
            for g,want in zip(guides,expected):
                self.assertAlmostEqual(g.degrees,want,places=3)
                self.assertAlmostEqual(math.degrees(g.incoming.angle(g.outgoing)),want,places=3)
                self.assertTrue(any(f"{want:.2f}°" in r for r in rows))
                if want<90:self.assertLess(g.incoming.x,-.999) # real incoming ray into the first component
                else:self.assertGreater(g.incoming.x,.999) # forward tangent extension
            self.assertFalse(any('junction' in r for r in m.annotation_rows(self.ctx,a,d,include_optional=False)))
        # Both conventions remain correct under rigid reflection and rotation.
        transform=Matrix.Rotation(.72,4,'Z') @ Matrix.Diagonal((-1.,1.,1.,1.))
        for part in (a,b):part.matrix_world=transform@part.matrix_world
        self.ctx.view_layer.update()
        self.assertEqual([round(g.degrees,2) for g in m.junction_display_geometry(self.ctx,a)],[40.86,139.14])
        self.settings.maintain_connected_parts=True

    def test_both_mode_deduplicates_right_angle(self):
        m=self.dimension_module();j=importlib.import_module(ROOT.name+".junctions")
        a=self.part("LINE_PROFILE",{"width":.02});b=self.part("LINE_PROFILE",{"width":.02})
        b.matrix_world=Matrix.Translation((.02,0,0)) @ Matrix.Rotation(math.pi/2,4,'Z')
        self.ctx.view_layer.update();j.connect_endpoints(a,1,b,0)
        self.assertTrue(hasattr(m,'junction_display_geometry'))
        self.settings.measure_angle_mode='BOTH'
        guides=m.junction_display_geometry(self.ctx,a)
        self.assertEqual(len(guides),1)
        self.assertAlmostEqual(guides[0].degrees,90.,places=3)
        self.assertLess(guides[0].incoming.x,-.999)

    def test_internal_step_corners_and_smooth_arc_spans(self):
        m=self.dimension_module()
        step=self.part("STEP_PROFILE",{"step_count":3,"step_tread":.02,"step_rise":.01,"nose_mode":"NONE"})
        self.settings.measure_angle_mode='INCLUDED'
        self.assertTrue(hasattr(m,"junction_display_geometry"))
        corners=m.junction_display_geometry(self.ctx,step)
        self.assertEqual(len(corners),5)
        for g in corners:self.assertAlmostEqual(g.degrees,90.,places=3)
        torus=self.part("TORUS_PROFILE",{"width":.04,"arc_depth":.02})
        self.assertEqual(m.junction_display_geometry(self.ctx,torus),[])
        groove=self.part("V_GROOVE_PROFILE",{"width":.04,"height":.02})
        self.assertTrue(m.junction_display_geometry(self.ctx,groove))

    def test_all_visible_component_shapes_against_dense_native_bezier_samples(self):
        # Independent reference: dense direct Bernstein samples of the
        # actual generated control points, not measurement helpers.
        palette=importlib.import_module(ROOT.name+".component_palette")
        m=self.dimension_module()
        expected_ids={"LINE_PROFILE","CHAMFER_PROFILE","V_GROOVE_PROFILE","REBATE_PROFILE","NOSE_COVE_PROFILE",
                      "SCOTIA_PROFILE","OVOLO_PROFILE","CAVETTO_PROFILE","CYMA_RECTA_PROFILE","CYMA_REVERSA_PROFILE",
                      "TORUS_PROFILE","QUIRK_BEAD","STEP_PROFILE","BEZIER_PROFILE"}
        self.assertEqual({entry[1] for entry in palette.VISIBLE_CATALOGUE},expected_ids)
        self.settings.maintain_connected_parts=False
        self.settings.measure_show_junctions=True;self.settings.measure_angle_mode='BOTH'
        self.ctx.scene.unit_settings.scale_length=.0254
        for kind in sorted(expected_ids):
            for fillets in (False,True):
                with self.subTest(kind=kind,fillets=fillets):
                    obj=self.part(kind,{"width":.04,"height":.025,"arc_depth":.015,
                        "arc_construction_mode":"ARC_DEPTH","shape_mode":"CIRCLE",
                        "start_enabled":fillets,"end_enabled":fillets,
                        "equal_fillets":False,"fillet_a":.008,"fillet_b":.006,
                        "start_direction":"CUSTOM","start_angle":-2.2,
                        "end_direction":"CUSTOM","end_angle":.9,
                        "step_count":3,"nose_mode":"ROUND"})
                    for mat in (Matrix.Identity(4),
                         Matrix.Translation((.11,-.09,0))@Matrix.Rotation(.83,4,'Z')@Matrix.Diagonal((-1.5,1.5,1.5,1.)),
                         Matrix.Rotation(-.47,4,'Z')@Matrix.Diagonal((1.7,.65,1.,1.))):
                        obj.matrix_world=mat;self.ctx.view_layer.update()
                        samples=[];length=0.
                        for spline in obj.data.splines:
                            points=spline.bezier_points
                            for a,b in zip(points,points[1:]):
                                controls=[tuple(obj.matrix_world@point) for point in (a.co,a.handle_right,b.handle_left,b.co)]
                                path=[]
                                for i in range(513):
                                    t=i/512;u=1-t
                                    weights=(u**3,3*u*u*t,3*u*t*t,t**3)
                                    path.append(tuple(sum(w*p[axis] for w,p in zip(weights,controls)) for axis in range(3)))
                                samples.extend(path)
                                length+=sum(math.dist(p,q) for p,q in zip(path,path[1:]))
                        d=m.measure_curve(obj)
                        self.assertGreater(d.length,0.)
                        self.assertAlmostEqual(d.length,length,delta=max(2e-7,d.length*1e-5))
                        for axis,actual in enumerate((d.width,d.height,d.thickness)):
                            want=max(p[axis] for p in samples)-min(p[axis] for p in samples)
                            self.assertAlmostEqual(actual,want,delta=max(2e-7,d.length*1e-5))
                        for mode in ('FRACTION','MM','CM','M','INCH','ARCH','SCENE'):
                            self.settings.measure_units=mode
                            for value in (d.length,d.width,d.height):
                                if value>1e-10:self.assertRegex(m.format_context(self.ctx,value),r'[1-9]')
                        self.assertTrue(hasattr(m,"junction_display_geometry"))
                        for g in m.junction_display_geometry(self.ctx,obj):
                            self.assertAlmostEqual(math.degrees(g.incoming.angle(g.outgoing)),g.degrees,delta=.03)
                    bpy.data.objects.remove(obj,do_unlink=True)
        self.settings.maintain_connected_parts=True

    def test_mixed_profile_chain_joint_angles_and_total_after_reflection(self):
        # A user-like moulding assembled from six different component types.
        # Orient actual end tangents to known turns, then connect them using
        # CPC's real junction operation.
        m=self.dimension_module();j=importlib.import_module(ROOT.name+".junctions")
        layout=importlib.import_module(ROOT.name+".dimension_layout")
        self.settings.maintain_connected_parts=False
        self.settings.measure_show_junctions=True;self.settings.measure_angle_mode='BOTH'
        self.settings.measure_show_size=True
        kinds=("LINE_PROFILE","OVOLO_PROFILE","CAVETTO_PROFILE","TORUS_PROFILE","CYMA_RECTA_PROFILE","STEP_PROFILE")
        turns=(0.,45.,139.14,90.,15.)
        chain=[]
        for i,kind in enumerate(kinds):
            obj=self.part(kind,{"width":.03,"height":.02,"arc_depth":.012,
                "arc_construction_mode":"ARC_DEPTH","shape_mode":"CIRCLE",
                "step_count":2})
            if chain:
                prev=chain[-1]
                a=prev.data.splines[0].bezier_points[-1]
                b=obj.data.splines[0].bezier_points[0]
                incoming=prev.matrix_world.to_3x3()@(a.co-a.handle_left)
                outgoing=b.handle_right-b.co
                angle=math.atan2(incoming.y,incoming.x)+math.radians(turns[i-1])-math.atan2(outgoing.y,outgoing.x)
                rotation=Matrix.Rotation(angle,4,'Z')
                obj.matrix_world=Matrix.Translation(prev.matrix_world@a.co-rotation@b.co)@rotation
                self.ctx.view_layer.update();j.connect_endpoints(prev,1,obj,0)
            chain.append(obj)
        def check():
            for i,turn in enumerate(turns):
                for obj,label in ((chain[i],"End junction"),(chain[i+1],"Start junction")):
                    guides=[g for g in m.junction_display_geometry(self.ctx,obj,chain) if g.label==label]
                    want=[180.-turn] if turn==90. else [180.-turn,turn]
                    self.assertEqual(len(guides),len(want))
                    for g,degree in zip(guides,want):
                        self.assertAlmostEqual(g.degrees,degree,delta=.003)
                        # Exercise actual graphical arc placement in a
                        # top-view projection of the world tangent rays.
                        plan=layout.place_angle((250,250),tuple(g.incoming)[:2],tuple(g.outgoing)[:2],
                            (55,14),(0,0,500,500),[])
                        self.assertIsNotNone(plan)
                        self.assertTrue(all(0<=x<=500 and 0<=y<=500 for x,y in plan.arc))
            summary=m.selection_summary(self.ctx,chain)
            self.assertEqual(len(summary.items),6)
            self.assertEqual(summary.skipped,0)
            self.assertGreater(summary.total,.18)
            return summary.total
        before=check()
        rigid=Matrix.Translation((.17,-.12,0))@Matrix.Rotation(.64,4,'Z')@Matrix.Diagonal((-1.,1.,1.,1.))
        for obj in chain:obj.matrix_world=rigid@obj.matrix_world
        self.ctx.view_layer.update()
        self.assertAlmostEqual(check(),before,places=6)
        self.settings.maintain_connected_parts=True
        self.settings.measure_show_size=False;self.settings.measure_show_junctions=False

    def test_closed_poly_and_custom_bezier_corners_without_cross_spline_junction(self):
        m=self.dimension_module()
        curve=bpy.data.curves.new("Native corner fixtures",'CURVE');curve.dimensions='3D'
        square=curve.splines.new('POLY');square.points.add(3);square.use_cyclic_u=True
        for point,co in zip(square.points,[(0,0,0,1),(.02,0,0,1),(.02,.02,0,1),(0,.02,0,1)]):point.co=co
        custom=curve.splines.new('BEZIER');custom.bezier_points.add(2)
        for point,co in zip(custom.bezier_points,[(.04,.04,0),(.06,.04,0),(.07,.05,0)]):
            point.co=co;point.handle_left_type='FREE';point.handle_right_type='FREE'
            # Collapsed endpoint handles exercise fallback to next available
            # nonzero tangent on a native cubic.
            point.handle_left=co;point.handle_right=co
        obj=bpy.data.objects.new("Native corner fixtures",curve);self.ctx.collection.objects.link(obj)
        self.ctx.view_layer.update();self.settings.measure_angle_mode='INCLUDED'
        angles=[round(g.degrees,2) for g in m.junction_display_geometry(self.ctx,obj)]
        self.assertEqual(angles,[90.,90.,90.,90.,135.])

    def test_toggle_read_only_and_registered(self):
        obj=self.part("LINE_PROFILE",{"width":.04})
        self.dimension_module()
        original=obj.data.as_pointer(),tuple(obj.matrix_world.translation),obj.id_properties_ensure().to_dict()
        self.settings.measure_dimensions=False
        self.assertEqual(bpy.ops.cpc.dimensions(),{'FINISHED'})
        self.assertTrue(self.settings.measure_dimensions)
        self.assertEqual(bpy.ops.cpc.dimensions(),{'FINISHED'})
        self.assertFalse(self.settings.measure_dimensions)
        self.assertEqual(original,(obj.data.as_pointer(),tuple(obj.matrix_world.translation),obj.id_properties_ensure().to_dict()))

result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Dimensions))
pkg.unregister()
if not result.wasSuccessful():raise SystemExit(1)
