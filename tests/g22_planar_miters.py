"""Measure real evaluated Blender bevels in world coordinates."""
import bpy,sys,unittest
from pathlib import Path
from mathutils import Vector as V,Matrix
sys.path.insert(0,str(Path(__file__).resolve().parents[2]))
import curve_profile_creator as pkg
from curve_profile_creator import geometry as g,assembly_editor as ed
pkg.register()
c=bpy.context
prof=bpy.data.curves.new("Profile",'CURVE')
prof.dimensions="2D"
ob=bpy.data.objects.new("test",prof)
c.collection.objects.link(ob)
g._add_vector_bezier_spline(prof,[V(q) for q in [(0,0,0),(.1,0,0),(.1,.02,0)]])
ob["cpc_profile"]=True
path=[V(q) for q in [(0,0,0),(0,0,1),(0,0,2),(-1,0,2),(-1,0,0)]]
def make(points=path,mode='AUTO'):
    o=g.create_sweep_path("Frame",[points],ob,c.collection,path_mode=mode)
    c.view_layer.update()
    return o
def vertices(o):
    e=o.evaluated_get(c.evaluated_depsgraph_get())
    m=e.to_mesh()
    pts=[o.matrix_world@v.co for v in m.vertices]
    e.to_mesh_clear()
    return pts
class Miters(unittest.TestCase):
    def test_open_and_closed(self):
        for pts in (path,path+[path[0]]):
            o=make(pts)
            self.assertEqual(o.data.dimensions,'2D')
            sp=o.data.splines[0]
            self.assertEqual(len(sp.bezier_points),4)
            self.assertEqual(sp.use_cyclic_u,len(pts)==6)
            for b in sp.bezier_points:
                self.assertEqual((b.handle_left_type,b.handle_right_type,b.radius),('VECTOR','VECTOR',1))
            v=vertices(o)
            sign=-1 if sp.use_cyclic_u else 1
            self.assertTrue(any(abs(p.x-sign*.1)<1.e-5 and p.z<.2 for p in v))
            self.assertTrue(any(abs(p.z-2-sign*.1)<1.e-5 for p in v))
            self.assertAlmostEqual(min(p.y for p in v),-.02,5)
            origin,x,y=ed.section_axes(o)
            self.assertLess(origin.length+(x-V((sign,0,0))).length+(y-V((0,-1,0))).length,1e-5)
    def test_reverse_cycle(self):
        o=make(list(reversed(path+[path[0]])))
        origin,x,y=ed.section_axes(o)
        self.assertLess((x-V((0,0,1))).length,1.e-5)
        self.assertTrue(any(abs(p.z-.1)<1.e-5 for p in vertices(o)))
    def test_planes(self):
        for angle in (.62,1.5707963):
            m=Matrix.Rotation(angle,3,'Z')
            pts=[m@p+V((2,3,4)) for p in path]
            o=make(pts)
            self.assertEqual(o.data.dimensions,'2D')
            for b,q in zip(o.data.splines[0].bezier_points,pts[:1]+pts[2:]):
                self.assertLess((o.matrix_world@b.co-q).length,1.e-5)
    def test_repair(self):
        o=make(mode='3D')
        linked=o.copy()
        c.collection.objects.link(linked)
        c.view_layer.objects.active=o
        o.select_set(True)
        self.assertEqual(bpy.ops.cpc.fix_miters(),{'FINISHED'})
        self.assertEqual(linked.data.dimensions,'3D')
        self.assertEqual(o.data.dimensions,'2D')
        self.assertEqual(o.data.bevel_object,ob)
        self.assertAlmostEqual(max(p.z for p in vertices(o)),2.1,5)
    def test_custom_radius(self):
        o=make(mode='3D')
        o.data.splines[0].bezier_points[0].radius=.5
        with self.assertRaises(ValueError):g.fix_miters(o)
        self.assertEqual(o.data.dimensions,'3D')
    def test_nonplanar(self):
        o=make(path[:-1]+[V((-1,1,0))])
        self.assertEqual(o.data.dimensions,'3D')
        with self.assertRaises(ValueError):g.fix_miters(o)
result=unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Miters))
pkg.unregister()
if not result.wasSuccessful():raise SystemExit(1)
