"""Modal assembly transform tests with real Blender geometry and simulated events."""
from pathlib import Path
import bpy,math,sys,importlib,unittest
from types import SimpleNamespace as NS
from mathutils import Vector as V
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import assembly_editor as ed,assemblies as a
class Gestures(unittest.TestCase):
    def setUp(self):
        r=NS(type='WINDOW',width=1100,height=800,x=0,y=0)
        area=NS(regions=[r],type='VIEW_3D',tag_redraw=lambda:None)
        self.c=NS(mode='OBJECT',scene=bpy.context.scene,preferences=bpy.context.preferences,area=area)
        s=ed.Canvas(self.c,None)
        s.window=NS(screen=NS(areas=[area]))
        self.s=ed.session=s
        self.addCleanup(setattr,ed,'session',None)
        geo={'splines':[dict(type='POLY',cyclic=True,points=[a.straight(pt,False) for pt in [(0,0),(.04,0),(.04,.02),(0,.02)]])]}
        s.members.extend([a.member(dict(name='Trim',geometry=geo)),dict(a.board(.01,.02),x=.08)])
        s.index=0
        s.zoom=3500
    def send(self,key,p=(0,0),value='PRESS',**kw):
        x,y=self.s.screen(p)
        e=NS(**dict(dict(type=key,value=value,mouse_x=x,mouse_y=y,shift=False,ctrl=False,alt=False),**kw))
        self.assertEqual(ed.CPC_OT_Assembly.modal(NS(state=self.s),self.c,e),{'RUNNING_MODAL'})
    def test_overlap_click_and_cache(self):
        s=self.s
        s.members.append(dict(s.members[0],id="overlap"))
        s.index=-1
        p=(.01,0)
        self.send("MOUSEMOVE",p)
        self.assertEqual(s.hover,2)
        cached=s.view(s.members[0])
        for i in (2,0):
            self.send("LEFTMOUSE",p)
            self.send("LEFTMOUSE",p,"RELEASE")
            self.assertEqual(s.index,i)
        self.assertIs(s.view(s.members[0]),cached)
        self.assertFalse(s.history)
    def test_empty_navigation(self):
        s=self.s
        s.index=-1
        for key in ("LEFTMOUSE","MIDDLEMOUSE"):
            before=s.center.copy()
            self.send(key,(-.05,0))
            self.send("MOUSEMOVE",(-.04,0))
            self.send(key,(-.04,0),"RELEASE")
            self.assertIsNone(s.pan)
            self.assertAlmostEqual(s.center.x-before.x,-.01,places=5)
        self.send("G",(.01,0))
        self.assertEqual(s.index,0)
        self.assertFalse(s.whole)
    def test_handles(self):
        s=self.s
        pivot=V((.02,.01))
        for key in ('ROTATE','SCALE'):
            p=s.world(s.handles()[key])
            self.send('LEFTMOUSE',p)
            self.assertEqual(s.mode,key)
            v=p-pivot
            end=pivot+(V((-v.y,v.x)) if key=='ROTATE' else 1.5*v)
            self.send('MOUSEMOVE',end,ctrl=True)
            self.send('LEFTMOUSE',end,'RELEASE',ctrl=True)
            self.assertFalse(s.mode)
        self.assertAlmostEqual(s.active['angle'],math.pi/2,places=5)
        self.assertAlmostEqual(s.active['scale'],1.5)
        lo,hi=s.extents()
        self.assertLess(((lo+hi)*.5-pivot).length,1e-6)
        self.assertLess((hi-lo-V((.03,.06))).length,1e-6)
        self.assertEqual(s.members[1]['scale'],1.)
    def test_flip_group(self):
        s=self.s
        self.send('A')
        self.send('X')
        self.assertEqual(len(s.members),2)
        self.assertAlmostEqual(s.members[1]['x'],-.08)
        self.assertAlmostEqual(s.extents()[0].x,-.04)
        self.send('Y')
        self.assertAlmostEqual(s.extents()[0].y,-.02)
        self.send('Z',ctrl=True)
        self.assertAlmostEqual(s.extents()[0].y,0)
        self.send('R',(.1,0));self.send('MOUSEMOVE',(0,.10),ctrl=True)
        self.send('RET')
        self.assertAlmostEqual(s.members[1]['y'],-.08)
        self.assertEqual(s.doc['origin'],[0.,0.])
    def test_fine_cancel(self):
        s=self.s
        self.send('S',(.06,.01))
        self.send('MOUSEMOVE',(.10,.01),shift=True,ctrl=True)
        self.assertAlmostEqual(s.active['scale'],1.1)
        self.send('ESC')
        self.assertEqual(s.active['scale'],1)
        self.send('R',(.06,.01))
        self.send('MOUSEMOVE',(.02,.05),shift=True,ctrl=True)
        self.assertAlmostEqual(s.active['angle'],math.radians(9))
        self.send('ESC')
        self.send('G',(.02,.01))
        self.send('MOUSEMOVE',(.04,.01),shift=True)
        self.assertAlmostEqual(s.active['x'],.002)
        self.send('ESC')
    def test_numeric(self):
        self.send('R',(.06,.01))
        for k in ('MINUS','FOUR','FIVE','RET'):self.send(k)
        self.assertAlmostEqual(self.s.active['angle'],-math.pi/4)
        self.send('S',(.06,.01))
        for k in ('TWO','RET'):self.send(k)
        self.assertAlmostEqual(self.s.active['scale'],2)
    def test_dimensions_and_commit(self):
        from unittest.mock import patch
        s=self.s
        s.doc['origin']=[.01,.02]
        self.send('A')
        self.send('R',(.07,.02))
        for k in ('THREE','ZERO','RET'):self.send(k)
        self.send('S',(.07,.02))
        for k in ('TWO','RET'):self.send(k)
        lo,hi=s.extents()
        obj=a.commit(bpy.context,s.doc,"Overall")
        self.assertEqual(len(obj.data.splines),1)
        out_lo,out_hi=a.size_tools.profile_bounds(obj)
        self.assertLess(((out_hi-out_lo).to_2d()-(hi-lo)).length,1e-6)
        settings=self.c.scene.cpc_settings
        settings.measure_units='MM'
        with patch.object(ed,'text') as label,patch.object(ed,'lines') as lines:
            settings.assembly_dimensions=False
            ed.draw_size(s,self.c)
            label.assert_not_called()
            lines.assert_not_called()
            settings.assembly_dimensions=True
            ed.draw_size(s,self.c)
            self.assertIn('mm',label.call_args.args[2])
            self.assertEqual(lines.call_count,2)
    def test_flip_insert_and_grid(self):
        s=self.s
        s.add(a.board(.02,.01))
        self.send('X',(.03,.02))
        self.assertEqual(s.active['fx'],-1)
        self.send('ESC')
        self.send('G',(.01,.01))
        self.send('X',(.01,.01))
        self.send('MOUSEMOVE',(.017,.015),ctrl=True)
        self.assertAlmostEqual(s.active['x'],.005)
        self.assertAlmostEqual(s.active['y'],0)
        self.send('RET')
        self.send('X')
        self.assertEqual(len(s.members),2)
        self.assertEqual(s.active['fx'],-1)
    def test_rotate_handle_cancel(self):
        s=self.s
        p=s.world(s.handles()['ROTATE'])
        self.send('LEFTMOUSE',p)
        self.send('MOUSEMOVE',(.07,.01))
        self.assertNotEqual(s.active['angle'],0)
        self.send('ESC')
        self.assertEqual(s.active['angle'],0)
        self.assertFalse(s.mode)
    def test_labels_follow_lines(self):
        from unittest.mock import patch
        s=self.s
        self.c.scene.cpc_settings.assembly_dimensions=True
        with patch.object(ed,'text') as label,patch.object(ed,'lines') as rails:
            ed.draw_size(s,self.c)
            self.assertEqual(label.call_count,2)
            self.assertTrue(label.call_args_list[0].args[2].startswith("W "))
            self.assertTrue(label.call_args_list[1].args[2].startswith("H "))
            lo,hi=map(s.screen,s.extents())
            self.assertLess(label.call_args_list[0].args[1],rails.call_args_list[0].args[0][0].y)
            self.assertLess(rails.call_args_list[0].args[0][0].y,lo.y)
            self.assertLess(label.call_args_list[1].args[0],rails.call_args_list[1].args[0][0].x)
            self.assertLess(rails.call_args_list[1].args[0][0].x,lo.x)
    def test_size_fallback_and_toggle(self):
        from unittest.mock import patch
        s=self.s
        self.c.region=s.region
        settings=self.c.scene.cpc_settings
        settings.assembly_dimensions=True
        with patch.object(ed,'text') as label,patch.object(ed,'lines'):
            s.region.width=s.region.height=100
            ed.draw_size(s,self.c)
            label.assert_not_called()
            self.assertEqual([v[0] for v in s.hidden_dimensions],['W','H'])
            settings.assembly_dimensions=False
            ed.draw_size(s,self.c)
            self.assertFalse(s.hidden_dimensions)
            settings.assembly_dimensions=True
            s.region.width,s.region.height=1100,800
            ed.draw_size(s,self.c)
            self.assertEqual(label.call_count,2)
    def test_dimension_clearance(self):
        from curve_profile_creator.dimension_layout import assembly_rail
        view=(10,10,890,590)
        box=(200,160,600,440)
        for axis in (0,1):
            result=assembly_rail(axis,box,(110,18),view,[],1)
            self.assertIsNotNone(result)
            a,b,label=result
            self.assertAlmostEqual((label[axis]+label[axis+2])/2,(a[axis]+b[axis])/2)
            self.assertLess(label[3-axis],a[1-axis])
            self.assertLess(a[1-axis],box[1-axis])
        # Flip to the opposite side at the bottom-left viewport corner.
        for axis in (0,1):
            a,b,label=assembly_rail(axis,(14,14,510,320),(150,22),view,[],1.5)
            self.assertGreater(a[1-axis],(510,320)[1-axis])
            self.assertGreater(label[1-axis],a[1-axis])
        # A guide board covering the left edge forces a safe outward offset.
        a,b,label=assembly_rail(1,box,(65,18),view,[(145,150,220,455)],1)
        self.assertLess(a[0],145)
        self.assertLess(label[2],a[0])
        self.assertIsNone(assembly_rail(0,(-80,-20,930,660),(65,18),view,[],1))
if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Gestures))
    pkg.unregister()
    if not result.wasSuccessful():raise SystemExit(1)
