"""Integration coverage for placement and placed component handle editing."""
import bpy, sys, importlib, unittest
from pathlib import Path
from mathutils import Matrix,Vector as V
from types import SimpleNamespace as NS
from unittest.mock import patch
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import component_handles as h,operators as op,library
c=bpy.context
area=next(a for a in c.screen.areas if a.type=='VIEW_3D')
region=next(r for r in area.regions if r.type=='WINDOW')
s=c.scene.cpc_settings
class Handles(unittest.TestCase):
    def setUp(self):
        for o in list(bpy.data.objects):bpy.data.objects.remove(o,do_unlink=True)
        s.build_session_id='g21';s.editing_profile_id='';s.handle_stage=True
        s.snap_grid=False;s.snap_axes=True;s.snap_endpoints=True
        self.addCleanup(setattr,h,'active',None)

    def make(self,k='OVOLO_PROFILE',anchor=0):
        cls=op.CPC_OT_PlaceArchitecturalComponent
        class Placement:
            modal=cls.modal
            _cleanup=cls._cleanup
            _finalize=cls._finalize
            _component_id=k
            _handle_stage=_dimension_mode=_snap_hit=None
            _rotate_mode=_flip_x=_flip_y=False
            _dimension_numeric=''
            _scale=1.
            _rotation_offset=0.
            anchor_index=anchor
            def report(self,level,msg):raise RuntimeError(msg)
        p=Placement()
        p._arch_params=h.recipes.normalize_parameters(k,dict(width=.03,height=.05,start_enabled=False,end_enabled=False))
        p._obj,p._parts,p._local_matrices,_=h.arch.create_preview(c,k,p._arch_params)
        ob=p._parts[0];ob['cpc_build_session_id']='g21'
        ob.matrix_world=Matrix.Translation((.2,.12,0))@Matrix.Rotation(.4,4,'Z')@Matrix.Diagonal((-1,1,1,1))
        c.view_layer.update()
        return p,ob

    def send(self,p,key):
        return p.modal(c,NS(type=key,value='PRESS',mouse_x=0,mouse_y=0))

    def test_all_shapes(self):
        for k in sorted(h.KINDS):
            for anchor in (0,1):
                p,ob=self.make(k,anchor)
                self.assertEqual(self.send(p,'LEFTMOUSE'),{'RUNNING_MODAL'})
                stage=p._handle_stage
                fixed=library.object_endpoint_world(ob,anchor)
                curve=ob.data
                for key in list(stage.points):
                    stage.apply(c,h.reshape(k,stage.p,key,V((.002,.003)),anchor))
                    self.assertLess((fixed-library.object_endpoint_world(ob,anchor)).length,1e-6)
                self.assertEqual(curve,ob.data)
                expected=[pt.co.copy() for pt in ob.data.splines[0].bezier_points]
                self.assertEqual(self.send(p,'RET'),{'FINISHED'})
                self.assertIsNone(h.active)
                actual=ob.data.splines[0].bezier_points
                self.assertEqual(len(expected),len(actual))
                for a,b in zip(expected,actual):self.assertLess((a-b.co).length,1e-6)
                self.assertTrue(bpy.ops.cpc.component_handles.poll())
                editor=h.Session(c,ob)
                editor.apply(c,h.toggle(editor.p,'start_enabled'))
                editor.apply(c,h.reshape(k,editor.p,'Start fillet',V((-.002,.003)),anchor),1)
                editor.finish(c,True)
                self.assertFalse(h.arch.controller_parameters(ob)['start_enabled'])
                self.assertLess((fixed-library.object_endpoint_world(ob,anchor)).length,1e-6)

    def test_cancel(self):
        p,ob=self.make()
        self.send(p,'LEFTMOUSE')
        self.send(p,'U')
        self.assertTrue(h.active.p['start_enabled'])
        self.assertEqual(self.send(p,'ESC'),{'CANCELLED'})
        self.assertIsNone(h.active)
        self.assertFalse(bpy.data.objects[:])

    def test_drag(self):
        p,ob=self.make()
        ob.matrix_world=Matrix.Identity(4)
        self.send(p,'LEFTMOUSE')
        stage=p._handle_stage
        with patch.object(h,'project',side_effect=lambda r,v,q:q.to_2d()*10000), patch.object(h,'local_mouse',side_effect=lambda r,v,m,q:q*.0001):
            stage.press(c,V((300,0)))
            self.assertEqual(stage.drag,'Size')
            stage.move(c,NS(ctrl=False,shift=True,alt=True),V((500,0)))
            self.assertAlmostEqual(stage.p['width'],.032,6)
            stage.move(c,NS(ctrl=True,shift=False,alt=False),V((520,0)))
            self.assertAlmostEqual(stage.p['width'],.035,6)
        self.send(p,'RET')
        self.assertAlmostEqual(ob.cpc_arch_width,.035,6)

    def test_hidden_options(self):
        for k in h.ROUND|h.CYMA:
            p=h.recipes.normalize_parameters(k,dict(arc_construction_mode='FULLNESS'))
            fields=lambda expanded:dict((v,u) for u,v in h.option_rows(k,p,expanded))
            self.assertNotIn('arc_construction_mode',fields(False))
            self.assertIn('arc_construction_mode',fields(True))
            self.assertIn('shape_mode' if k in h.ROUND else 'bias',fields(True))
            self.assertEqual(h.toggle(p,'arc_construction_mode')['arc_construction_mode'],'ARC_DEPTH')

    def test_options_click_scrub_and_reopen(self):
        p,ob=self.make()
        self.send(p,'LEFTMOUSE')
        ed=p._handle_stage
        self.assertEqual(ed.p['arc_construction_mode'],'ARC_DEPTH')
        with patch.object(h.hud,'hit_test_dimension',side_effect=['options','arc_construction_mode','shape_mode','fullness']):
            for i in range(4):ed.press(c,V((50,50)))
        self.assertTrue(ed.expanded)
        self.assertEqual(ed.p['arc_construction_mode'],'FULLNESS')
        shape=ed.p['shape_mode']
        ed.move(c,NS(shift=False),V((90,50)))
        self.assertGreater(ed.p['fullness'],1.)
        full=ed.p['fullness']
        self.send(p,'RET')
        self.assertEqual(ob.cpc_arch_shape_mode,shape)
        self.assertAlmostEqual(ob.cpc_arch_fullness,full,5)
        self.assertEqual(bpy.ops.cpc.commit_profile(),{'FINISHED'})
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        self.assertEqual(c.object.cpc_arch_shape_mode,shape)
        self.assertAlmostEqual(c.object.cpc_arch_fullness,full,5)

    def test_optical(self):
        p,ob=self.make('SCOTIA_PROFILE')
        self.send(p,'LEFTMOUSE')
        ed=p._handle_stage
        ed.apply(c,dict(ed.p,scotia_mode='OPTICAL'))
        for key in ['P1','P2']:
            current=ed.points[key]
            ed.apply(c,h.reshape(ed.kind,ed.p,key,V((.001,0)),0))
            self.assertAlmostEqual(ed.points[key].x-current.x,.001,6)
        self.send(p,'RET')
        self.assertEqual(ob.cpc_arch_scotia_mode,'OPTICAL')

    def test_pinned_fillet(self):
        p,ob=self.make('CAVETTO_PROFILE')
        p._snap_hit=('dummy',0)
        fixed=library.object_endpoint_world(ob,0)
        self.send(p,'LEFTMOUSE')
        self.send(p,'U')
        ed=p._handle_stage
        before=ed.points['Start fillet']
        ed.apply(c,h.reshape(ed.kind,ed.p,'Start fillet',V((-.003,.002)),0))
        self.assertFalse(ed.p['equal_fillets'])
        self.assertGreater((ed.points['Start fillet']-before).length,.003)
        self.assertLess((library.object_endpoint_world(ob,0)-fixed).length,1e-6)
        self.send(p,'ESC')

    def test_skip_stage(self):
        p,ob=self.make()
        s.handle_stage=False
        self.assertEqual(self.send(p,'LEFTMOUSE'),{'FINISHED'})
        self.assertIsNone(h.active)
        s.handle_stage=True

    def test_diagonal_endpoints(self):
        for k in sorted(h.KINDS):
            for anchor in (0,1):
                p,ob=self.make(k,anchor)
                self.send(p,'LEFTMOUSE')
                ed=p._handle_stage
                fixed=library.object_endpoint_world(ob,anchor)
                old=ed.world('Size')
                ed.frame=ob.matrix_world.copy()
                ed.angle=0.
                ed.drag='Size'
                ed.base=dict(ed.p)
                ed.origin=ed.points['Size']
                ed.delta=ed.last=V((0,0))
                d=V((.005,.014))
                with patch.object(h,'local_mouse',return_value=d):
                    ed.move(c,NS(ctrl=False,shift=False,alt=True),V((0,0)))
                target=old+ed.frame.to_3x3()@d.to_3d()
                self.assertLess((target-ed.world('Size')).length,2e-6,k)
                self.assertLess((fixed-library.object_endpoint_world(ob,anchor)).length,2e-6,k)
                self.send(p,'RET')
                self.assertLess((target-library.object_endpoint_world(ob,1-anchor)).length,2e-6,k)

    def test_nose_and_rebate(self):
        p,ob=self.make(h.NOSE)
        self.send(p,'LEFTMOUSE')
        ed=h.active
        self.assertIn('Nose depth',ed.points)
        self.assertIn('Cove depth',ed.points)
        start=dict(ed.p)
        ed.apply(c,h.reshape(h.NOSE,ed.p,'Nose depth',V((0,.004)),0))
        self.assertAlmostEqual(ed.p['arc_depth'],start['arc_depth']+.004)
        self.assertEqual(ed.p['secondary_arc_depth'],start['secondary_arc_depth'])
        end=ed.points['Size']
        v=ed.points['Cove depth']-ed.points['Nose width'].lerp(end,.5)
        ed.apply(c,h.reshape(h.NOSE,ed.p,'Cove depth',v.normalized()*.002,0))
        self.assertAlmostEqual(ed.p['secondary_arc_depth'],start['secondary_arc_depth']+.002)
        self.send(p,'RET')
        self.assertAlmostEqual(ob.cpc_arch_secondary_arc_depth,start['secondary_arc_depth']+.002)
        p,ob=self.make(h.REBATE)
        self.send(p,'LEFTMOUSE')
        ed=h.active
        ed.apply(c,h.reshape(h.REBATE,ed.p,'Rebate depth',V((.01,-.003)),0))
        self.assertAlmostEqual(ed.p['height'],.053)
        self.assertAlmostEqual(ed.p['width'],.03)
        self.send(p,'RET')

    def test_reversa_both_modes(self):
        p,ob=self.make('CYMA_REVERSA_PROFILE')
        self.send(p,'LEFTMOUSE')
        ed=h.active
        for _ in range(3):
            pts=ob.data.splines[0].bezier_points
            v=pts[-1].co-pts[0].co
            self.assertGreater(v.cross(pts[0].handle_right-pts[0].co).length,1e-6)
            self.assertGreater(v.cross(pts[-1].co-pts[-1].handle_left).length,1e-6)
            ed.apply(c,h.toggle(ed.p,'arc_construction_mode'))
        self.send(p,'RET')
        editor=h.Session(c,ob)
        self.assertTrue(editor.expanded)
        self.assertIn('convex_fullness',[k for _,k in h.option_rows(editor.kind,editor.p,editor.expanded)])
        editor.finish(c,True)

    def test_transform_before_and_after(self):
        for kind in ('CAVETTO_PROFILE','BEZIER_PROFILE'):
            p,ob=self.make(kind,1)
            fixed=library.object_endpoint_world(ob,1)
            def send(key,x=0,mode='PRESS'):
                return p.modal(c,NS(type=key,mouse_x=region.x+x,mouse_y=region.y,ctrl=False,alt=False,shift=False,value=mode))
            send('LEFTMOUSE')
            send('R')
            send('MOUSEMOVE',65,'NOTHING')
            send('LEFTMOUSE')
            send('S')
            send('MOUSEMOVE',150,'NOTHING')
            send('RET')
            self.assertLess((library.object_endpoint_world(ob,1)-fixed).length,2e-6)
            self.assertGreater(ob.cpc_arch_width,.03)
            if kind=='BEZIER_PROFILE':continue
            editor=h.Session(c,ob)
            matrix=ob.matrix_world.copy()
            editor.event(c,NS(type='R',mouse_x=0,mouse_y=0,value='PRESS'))
            editor.event(c,NS(type='MOUSEMOVE',mouse_x=30,mouse_y=0,value='NOTHING',ctrl=False,shift=False))
            self.assertNotEqual(matrix,ob.matrix_world)
            editor.finish(c,True)
            self.assertAlmostEqual(ob.cpc_part_rotation,0.,5)
            for a,b in zip(ob.matrix_world,matrix):self.assertLess((a-b).length,1e-6)

    def test_hud_transform_rows_and_live_overlay(self):
        p,ob=self.make('CYMA_REVERSA_PROFILE')
        h.hud.begin_modal('g21',area_ptr=area.as_pointer(),region_ptr=region.as_pointer())
        self.addCleanup(h.hud.clear_modal)
        self.send(p,'LEFTMOUSE')
        ed=h.active
        with patch.object(h.hud,'_marker'),patch.object(h.hud,'_draw_hud_rows') as draw:
            ed.draw(c)
            keys=[r[2] for r in draw.call_args.args[1]]
        self.assertIn('Rotate',keys)
        self.assertIn('Scale',keys)
        self.assertIn('options',keys)
        self.assertGreater(len(h.hud._STATE.preview_chains[0]),32)
        with patch.object(h.hud,'hit_test_dimension',return_value='Scale'):
            ed.press(c,V((20,10)))
            ed.move(c,NS(shift=False,ctrl=False),V((135,10)))
            self.assertGreater(ed.p['width'],.03)
        self.send(p,'ESC')

    def test_placed_cavetto_recommit(self):
        p,ob=self.make('CAVETTO_PROFILE')
        self.send(p,'LEFTMOUSE')
        self.send(p,'RET')
        ed=h.Session(c,ob)
        ed.frame=ob.matrix_world.copy()
        ed.angle=0.
        ed.drag='Size'
        ed.base=dict(ed.p)
        ed.origin=ed.points['Size']
        ed.delta=ed.last=V((0,0))
        dest=ed.world('Size')+ed.frame.to_3x3()@V((.004,.02,0))
        with patch.object(h,'local_mouse',return_value=V((.004,.02))):
            ed.move(c,NS(shift=False,ctrl=False,alt=True),V((0,0)))
        self.assertLess((ed.world('Size')-dest).length,1e-6)
        ed.finish(c,False)
        before=library.object_endpoint_world(ob,1)-library.object_endpoint_world(ob,0)
        self.assertEqual(bpy.ops.cpc.commit_profile(),{'FINISHED'})
        self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
        after=library.object_endpoint_world(c.object,1)-library.object_endpoint_world(c.object,0)
        self.assertLess((after-before).length,1e-6)

    def test_limit_shapes(self):
        for k in h.CYMA:
            for mode in ('ARC_DEPTH','FULLNESS'):
                p,ob=self.make(k)
                self.send(p,'LEFTMOUSE')
                ed=h.active
                for b in (0., .001, .15, .5, .999, 1., 0.):
                    src=dict(ed.p,bias=b,arc_construction_mode=mode,concave_fullness=12.,convex_fullness=11.)
                    src.pop('arc_depth',None)
                    ed.apply(c,src)
                    self.assertAlmostEqual(ed.p['bias'],b,6)
                    pts=ob.data.splines[0].bezier_points
                    self.assertTrue(all((a.co-z.co).length>1.e-9 for a,z in zip(pts,pts[1:])))
                    self.assertAlmostEqual(h.recipes.scale_length_parameters(k,ed.p,.1)['bias'],b,6)
                self.send(p,'RET')
                editor=h.Session(c,ob)
                self.assertEqual(editor.p['bias'],0.)
                self.assertAlmostEqual(editor.p['concave_fullness'],12.)
                editor.apply(c,h.reshape(k,editor.p,'Bias',V((.015,.025)),0))
                self.assertAlmostEqual(editor.p['bias'],.5,5)
                editor.finish(c,True)
                self.assertEqual(h.arch.controller_parameters(ob)['bias'],0.)

    def test_extreme_rounds(self):
        for kind in h.ROUND|h.CYMA|{h.NOSE,'SCOTIA_PROFILE'}:
            for f in (.05,1.,1.8,1.8001,2.,3.,8.,12.):
                p=h.recipes.normalize_parameters(kind,dict(width=.02,height=.04,arc_construction_mode='FULLNESS',
                    fullness=f,secondary_fullness=f,convex_fullness=f,concave_fullness=f))
                self.assertAlmostEqual(p['fullness'],f)
                spans=h.semantic_paths.generate(kind,p).segments
                for span in spans:
                    self.assertGreater((V(span.p1)-V(span.p0)).length,1e-7)
                for a,b in zip(spans,spans[1:]):
                    self.assertLess((V(a.p1)-V(b.p0)).length,1e-7)
                    if kind!=h.NOSE:
                        self.assertGreater((V(a.p1)-V(a.h1)).normalized().dot((V(b.h0)-V(b.p0)).normalized()),.9999)
                if kind in h.ROUND-{'TORUS_PROFILE'}:
                    for span in spans:
                        for axis in (0,1):
                            coords=[pt[axis] for pt in (span.p0,span.h0,span.h1,span.p1)]
                            self.assertTrue(all(a<=b+1e-9 for a,b in zip(coords,coords[1:])))
                    q=h.reshape(kind,p,'Fullness',V((0.,0.)),0)
                    self.assertAlmostEqual(q['fullness'],f,4)

    def test_step_and_groove_adjustments(self):
        for anchor in (0,1):
            for equal in (True,False):
                p=h.recipes.normalize_parameters(h.STEP,dict(step_count=4,step_index=2,equal_steps=equal,nose_mode='ROUND'))
                for axis,field in enumerate(('Tread','Rise')):
                    def relative(p):
                        pts=h.markers(h.STEP,p,anchor)
                        spans=h.semantic_paths.generate(h.STEP,p).segments
                        return pts[field]-V(spans[-1].p1 if anchor else spans[0].p0)
                    q=h.reshape(h.STEP,p,field,V((.001,.001)),anchor)
                    self.assertAlmostEqual((relative(q)-relative(p))[axis],.001,6)
                    if not equal:
                        self.assertEqual(h.semantic_paths.step_size(q,1),h.semantic_paths.step_size(p,1))
            p=h.recipes.normalize_parameters(h.GROOVE,dict(height=.01))
            self.assertAlmostEqual(h.reshape(h.GROOVE,p,'Groove depth',V((0,-.002)),anchor)['height'],.012)

    def test_library_bounds(self):
        from curve_profile_creator import user_profiles
        doc=dict(geometry=dict(splines=[dict(type='BEZIER',bezier_points=[
            dict(co=(0,0,0),handle_right=(0,.04,0)),dict(co=(.02,0,0),handle_left=(.02,.04,0))])]))
        dims=user_profiles._preview_dimensions(doc)
        self.assertAlmostEqual(dims['height'],.03)
        self.assertAlmostEqual(dims['width'],.02)

    def test_limit_commit(self):
        for k,mode,b in [('CYMA_RECTA_PROFILE','FULLNESS',0.),('CYMA_REVERSA_PROFILE','ARC_DEPTH',0.),
                         ('CYMA_REVERSA_PROFILE','FULLNESS',1.),('CAVETTO_PROFILE','FULLNESS',.5)]:
            self.setUp()
            p,ob=self.make(k)
            self.send(p,'LEFTMOUSE')
            ed=h.active
            src=dict(ed.p,bias=b,arc_construction_mode=mode,concave_fullness=12.,convex_fullness=12.,fullness=12.)
            src.pop('arc_depth',None)
            ed.apply(c,src)
            self.send(p,'RET')
            n=len(ob.data.splines[0].bezier_points)
            self.assertEqual(bpy.ops.cpc.commit_profile(),{'FINISHED'})
            self.assertEqual(bpy.ops.cpc.reopen_profile(),{'FINISHED'})
            result=h.arch.controller_parameters(c.object)
            self.assertEqual(len(c.object.data.splines[0].bezier_points),n)
            self.assertAlmostEqual(result['bias'],b,5)
            self.assertAlmostEqual(result['fullness'],12.)
            self.assertAlmostEqual(result['convex_fullness'],12.)

    def test_name_menu(self):
        from curve_profile_creator import ui,user_profiles
        cls=ui.CPC_OT_PresetNames
        items=[(str(i),str(i)) for i in range(20)]
        class Picker:
            invoke=cls.invoke
            modal=cls.modal
            cancel=cls.cancel
            draw_names=cls.draw_names
        ctx=NS(area=c.area,region=region,scene=NS(cpc_settings=NS(user_profile_selected='2')),
               preferences=c.preferences,temp_override=c.temp_override,window_manager=NS(modal_handler_add=lambda self:None))
        with patch.object(user_profiles,'enum_items',return_value=items):
            menu=Picker()
            event=NS(mouse_y=region.y+200,mouse_x=region.x+100,type='DOWN_ARROW',value='PRESS')
            self.assertEqual(menu.invoke(ctx,event),{'RUNNING_MODAL'})
            self.assertEqual(menu.modal(ctx,event),{'RUNNING_MODAL'})
            event.type='RET'
            self.assertEqual(menu.modal(ctx,event),{'FINISHED'})
            self.assertEqual(ctx.scene.cpc_settings.user_profile_selected,'3')
            self.assertFalse(ui._picker_handles)
            menu.invoke(ctx,event)
            event.type='LEFTMOUSE'
            event.mouse_y=region.y+menu.top-1.5*menu.pitch
            event.mouse_x=region.x+menu.left+10
            expected=items[menu.first+1][0]
            self.assertEqual(menu.modal(ctx,event),{'FINISHED'})
            self.assertEqual(ctx.scene.cpc_settings.user_profile_selected,expected)
            self.assertFalse(ui._picker_handles)

    def test_bias_range_across_scales(self):
        from itertools import product
        sizes=(1.e-6,1.e-5,.0001,.01,.1,1.)
        biases=(0.,.000011,.0001,.001,.01,.5,.99,.999,.99999,1.)
        for k,w,height,b in product(h.CYMA,sizes,sizes,biases):
            p=h.recipes.normalize_parameters(k,dict(width=w,height=height,bias=b,arc_construction_mode='ARC_DEPTH'))
            spans=h.semantic_paths.generate(k,p).segments
            self.assertAlmostEqual(p['bias'],b,delta=2.e-5)
            self.assertAlmostEqual(spans[-1].p1[0],w,delta=1.e-7)
            self.assertAlmostEqual(spans[-1].p1[1],height,delta=1.e-7)

    def test_axes(self):
        q=V((1.01,2.02,0))
        refs=[V((1,8,0)),V((9,2,0))]
        def resolve(points):return h.snap.aligned_target(q,points,lambda q:q.to_2d()*100,4,axes=True,endpoints=True,grid=(V((0,0,0)),.25))
        self.assertEqual(resolve(refs)[0],V((1,2,0)))
        self.assertEqual(resolve(refs+[V((1.02,2.03,0))])[2],'Endpoint')
        self.assertAlmostEqual(h.snap.grid_step(NS(snap_grid_spacing=.01,snap_divisions=5),NS(ctrl=True,shift=True)),.0002)

with c.temp_override(area=area,region=region):
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Handles))
pkg.unregister()
if not result.wasSuccessful():raise SystemExit(1)
