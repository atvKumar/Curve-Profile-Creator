"""Blender background integration for portable assembly presets and sweep output."""
import bpy,sys,importlib,tempfile,unittest,os,json
from pathlib import Path
from mathutils import Vector
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root.parent))
pkg=importlib.import_module(root.name)
pkg.register()
from curve_profile_creator import assemblies as a, user_profiles as lib, geometry
C=bpy.context
S=C.scene.cpc_settings
def section():
    return a.member({'name':'Crown','geometry':{'splines':[{'type':'BEZIER','bezier_points':[
        dict(co=[0,.04,0],handle_left=[0,.04,0],handle_right=[.03,.04,0]),
        dict(co=[.06,0,0],handle_left=[.06,.02,0],handle_right=[.06,0,0])]}]}})
class Cases(unittest.TestCase):
    def test_closure(self):
        m=section()
        for mode,n in [('OPEN',2),('CORNER',3),('BACK',4),('DIRECT',2)]:
            m.update(close=mode,depth=.01)
            sp=a.shapes(m)[0]
            self.assertEqual(sp['cyclic'],mode!='OPEN')
            self.assertEqual(len(sp['bezier_points']),n)
            self.assertEqual(len(m['geometry']['splines'][0]['bezier_points']),2)
    def test_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            S.user_profile_library_path=tmp
            x,y=section(),section()
            y.update(x=.1,fx=-1,angle=.5)
            d=a.empty(C);d.update(members=[x,y,a.board(.1,.02)],origin=[.01,.02])
            o=a.commit(C,d,'Test')
            self.assertEqual(len(o.data.splines),2)
            p=geometry.create_sweep_path('test',[[Vector((0,0,0)),Vector((0,2,0))]],o,C.scene.collection)
            x['x']=.005
            a.commit(C,d,'Test',o)
            self.assertEqual(p.data.bevel_object,o)
            self.assertAlmostEqual(o.data.splines[0].bezier_points[0].co.x,-.005)
            key=a.save(S,o,'Test','Crown','trim')
            lib.refresh_library(S)
            self.assertEqual(lib.metadata_for_identifier(S,key)['profile_type'],'ASSEMBLY')
            dims=lib.metadata_for_identifier(S,key)['dimensions']
            self.assertEqual(dims['paths'],2)
            self.assertEqual(dims['members'],3)
            self.assertEqual(dims['details'],('2 profiles','1 guide board','Open'))
            lo,hi=a.bounds(a.output(d)[0]['splines'])
            self.assertAlmostEqual(dims['width'],hi.x-lo.x)
            self.assertAlmostEqual(dims['height'],hi.y-lo.y)
            r,doc=lib.load_profile_preset(C,S,key)
            self.assertNotEqual(o,r)
            self.assertNotEqual(a.read(o)['members'][0]['id'],a.read(r)['members'][0]['id'])
            self.assertEqual(len(a.read(r)['members']),3)
            self.assertEqual(len(r.data.splines),2)
            self.assertEqual(len(json.loads(r['cpc_spline_owners'])),2)
            self.assertTrue(any(f.endswith('.png') for f in os.listdir(tmp)))
            lib.delete_preset(S,key)
            self.assertEqual(len(r.data.splines),2)
    def test_canvas_events(self):
        from curve_profile_creator import assembly_editor as ed
        from types import SimpleNamespace as NS
        r=NS(type='WINDOW',width=1000,height=700,x=0,y=0)
        area=NS(regions=[r],type='VIEW_3D',tag_redraw=lambda:None)
        ctx=NS(mode="OBJECT",scene=C.scene,preferences=C.preferences,area=area)
        s=ed.Canvas(ctx,None)
        s.window=NS(screen=NS(areas=[area]))
        op=NS(state=s)
        ed.session=s
        self.addCleanup(setattr,ed,'session',None)
        def send(key,pt,value='PRESS',ctrl=False):
            x,y=s.screen(pt)
            e=NS(type=key,value=value,mouse_x=x,mouse_y=y,ctrl=ctrl,shift=False)
            self.assertEqual(ed.CPC_OT_Assembly.modal(op,ctx,e),{'RUNNING_MODAL'})
        s.add(a.board(.1,.015))
        send("LEFTMOUSE",(0,0))
        s.add(section())
        send("MOUSEMOVE",(.1,.015))
        send("LEFTMOUSE",(.1,.015))
        self.assertAlmostEqual(s.active['x'],.1)
        self.assertAlmostEqual(s.active['y'],.015)
        send('LEFTMOUSE',(.1,.055))
        send('MOUSEMOVE',(.06,.055))
        self.assertAlmostEqual(s.active['x'],.06)
        send('ESC',(.06,.055))
        self.assertAlmostEqual(s.active['x'],.1)
        ed.action(s,"ORIGIN")
        send("LEFTMOUSE",(.099,.015))
        self.assertAlmostEqual(s.doc['origin'][0],.1)
        ed.action(s,'COPY')
        send("ESC",(.1,.015))
        self.assertEqual(len(s.members),2)
        ed.action(s,"BACK")
        send("LEFTMOUSE",(0,.005))
        self.assertEqual(s.active['close'],'BACK')
        self.assertAlmostEqual(s.active['depth'],.1)
        self.assertEqual(len(a.output(s.doc)[0]['splines']),1)
    def test_poly_and_intersection(self):
        m=a.member({'name':'Poly','geometry':{'splines':[{'type':'POLY','points':[
            dict(co=[x,y,0,1]) for x,y in [(0,0),(1,1),(2,-1),(3,0)]]}]}})
        m['close']='DIRECT'
        with self.assertRaises(ValueError):a.shapes(m)
        m['close']='OPEN'
        self.assertEqual(len(a.shapes(m)[0]['points']),4)
        with self.assertRaises(ValueError):a.output(dict(a.empty(C),members=[a.board(1,1)]))
    def test_units(self):
        d=a.empty(C);d['unit']=.01;d['members']=[a.board(2,1)]
        a.convert_units(d,C)
        self.assertAlmostEqual(a.bounds(a.shapes(d['members'][0]))[1].x,.02)
    def test_live_sweep(self):
        m=section()
        m.update(close='CORNER')
        d=dict(a.empty(C),members=[m,dict(section(),x=.1,close='DIRECT'),a.board(1,1)])
        o=a.commit(C,d,'Combined')
        path=geometry.create_sweep_path('Path',[[Vector((0,0,0)),Vector((0,2,0))]],o,C.scene.collection)
        def faces():
            C.view_layer.update()
            ev=path.evaluated_get(C.evaluated_depsgraph_get())
            mesh=ev.to_mesh()
            n=len(mesh.polygons)
            ev.to_mesh_clear()
            return n
        count=faces()
        self.assertGreater(count,0)
        d['members'].pop(1)
        a.commit(C,d,'Combined',o)
        self.assertLess(faces(),count)
        self.assertGreater(faces(),0)
if __name__=='__main__':
    result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Cases))
    pkg.unregister()
    if not result.wasSuccessful():raise SystemExit(1)
