"""Pure G4.1 recipe regression; python tests/g4_directional_extensions.py."""
import importlib
import math
import sys
import types
import unittest
from pathlib import Path

pkg = types.ModuleType("_cpc_test")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__] = pkg
r = importlib.import_module(pkg.__name__+".architectural_recipes")


def point(item, endpoint):
    seg = item.geometry.segments[0 if endpoint == 0 else -1]
    return r._transform_point(seg.p0 if endpoint == 0 else seg.p1,
                              item.translation, item.rotation)


class Extensions(unittest.TestCase):
    def assertPoint(self, a, b):
        self.assertLess(math.dist(a,b), 1e-9)

    def test_opposite_and_continuity(self):
        for ident in r.DIRECTIONAL_COMPONENTS-frozenset(r.semantic_paths.CORES):
            parts = r.layout_recipe(ident, {"start_direction":"NEG_X","end_direction":"POS_X"})
            self.assertEqual(len(parts),3)
            self.assertPoint(point(parts[0],0),(0,0))
            for a,b in zip(parts,parts[1:]):
                self.assertPoint(point(a,1),point(b,0))
            self.assertPoint(r._rotate(parts[0].geometry.start_tangent,parts[0].rotation),(1,0))
            self.assertPoint(r._rotate(parts[-1].geometry.end_tangent,parts[-1].rotation),(1,0))

    def test_independent_directions_preserve_core(self):
        for ident in r.DIRECTIONAL_COMPONENTS-frozenset(r.semantic_paths.CORES):
            a = r.layout_recipe(ident, {"start_direction":"NEG_X","end_direction":"POS_X"})
            b = r.layout_recipe(ident, {"start_direction":"POS_Y","end_direction":"CUSTOM","end_angle":math.pi/3})
            self.assertAlmostEqual(a[1].rotation,b[1].rotation)
            self.assertEqual(a[1].geometry,b[1].geometry)
            self.assertPoint(r._rotate(b[0].geometry.start_tangent,b[0].rotation),(0,-1))
            self.assertPoint(r._rotate(b[2].geometry.end_tangent,b[2].rotation),(0.5,math.sqrt(3)/2))
            for left,right in zip(b,b[1:]):
                self.assertPoint(point(left,1),point(right,0))

    def test_legacy_and_resize(self):
        for ident in r.DIRECTIONAL_COMPONENTS-frozenset(r.semantic_paths.CORES):
            self.assertEqual(r.layout_recipe(ident),r.layout_recipe(ident,{"start_direction":"TANGENT","end_direction":"TANGENT"}))
            p=r.scale_length_parameters(ident,{"start_direction":"NEG_Y","end_direction":"CUSTOM","end_angle":0.7,"equal_fillets":False,"fillet_a":.01,"fillet_b":.02},2)
            self.assertAlmostEqual(p["fillet_a"],.02)
            self.assertAlmostEqual(p["fillet_b"],.04)
            self.assertEqual(p["start_direction"],"NEG_Y")
            self.assertAlmostEqual(p["end_angle"],.7)

    def test_directional_residual(self):
        for ident in r.DIRECTIONAL_COMPONENTS-frozenset(r.semantic_paths.CORES):
            old = r.layout_recipe(ident, {"start_direction":"NEG_X","end_direction":"POS_X"})
            new = r.layout_recipe(ident, {"start_direction":"POS_Y","end_direction":"NEG_Y","arc_depth":.008})
            for anchor in (0,1):
                carried=0.0
                for i in (range(3) if anchor==0 else range(2,-1,-1)):
                    carried += r.directional_turn_delta(old,new,i,anchor)
                    self.assertAlmostEqual(math.sin(carried),math.sin(new[i].rotation-old[i].rotation),places=8)
                    self.assertAlmostEqual(math.cos(carried),math.cos(new[i].rotation-old[i].rotation),places=8)
                    attr="end_tangent" if anchor==0 else "start_tangent"
                    carried += r._angle(getattr(new[i].geometry,attr))-r._angle(getattr(old[i].geometry,attr))

if __name__=="__main__":
    unittest.main()
