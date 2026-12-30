"""Run with python tests/g3_draw_math.py; no Blender required."""
import importlib
import math
from pathlib import Path
import sys
import types
import unittest

pkg = types.ModuleType("_cpc_test")
pkg.__path__ = [str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__] = pkg
g = importlib.import_module(pkg.__name__+".draw_geometry")

class DrawMath(unittest.TestCase):
    def test_bezier_drag_defines_both_adjacent_handles(self):
        a=g.bezier_span((0,0),(1,1),start_handle=(.3,0),end_handle=(0,.4))
        b=g.bezier_span((1,1),(2,1),start_handle=(0,.4))
        spec=g.bezier_spec(a+b,aligned_indices=(0,1))
        self.assertEqual(spec["points"][1]["handle_left_type"],"ALIGNED")
        self.assertEqual(spec["points"][0]["handle_right"],[.3,0,0])
        self.assertEqual(spec["points"][1]["handle_left"],[1,.6,0])
        self.assertEqual(spec["points"][1]["handle_right"],[1,1.4,0])
        self.assertEqual(g.bezier_span((0,0),(1,0)),g.line_span((0,0),(1,0)))

    def test_split_cubic_preserves_every_sample(self):
        controls=((0.,0.,0.),(2.,3.,1.),(-1.,4.,0.),(3.,1.,2.))
        left,right=g.split_cubic(controls,.37)
        self.assertEqual(left[0],controls[0]);self.assertEqual(right[-1],controls[-1])
        self.assertEqual(left[-1],right[0])
        def eval_cubic(c,t):
            u=1-t
            return tuple(u**3*c[0][k]+3*u*u*t*c[1][k]+3*u*t*t*c[2][k]+t**3*c[3][k] for k in range(3))
        for i in range(101):
            t=i/100
            original=eval_cubic(controls,t)
            split=eval_cubic(left,t/.37) if t<=.37 else eval_cubic(right,(t-.37)/.63)
            for a,b in zip(original,split):self.assertAlmostEqual(a,b,places=10)

    def test_line_arc_line(self):
        a = g.line_span((0,0),(1,0))
        b = g.tangent_arc_span((1,0),g.end_tangent(a),(2,1))
        c = g.line_span((2,1),(2,2))
        self.assertAlmostEqual(g.end_tangent(b)[0],0,places=7)
        self.assertAlmostEqual(g.end_tangent(b)[1],1,places=7)
        spec = g.bezier_spec(a+b+c)
        self.assertEqual(spec["points"][0]["co"],[0,0,0])
        self.assertEqual(spec["points"][-1]["co"],[2,2,0])
        self.assertFalse(spec["cyclic"])
        self.assertTrue(all(p["handle_left_type"]=="FREE" for p in spec["points"]))
    def test_arc_directions_and_major(self):
        for target, direction in [((1,1),1),((1,-1),-1),((-1,1),1),((-1,-1),-1)]:
            spans = g.tangent_arc_span((0,0),(1,0),target)
            self.assertEqual(spans[0].p0,(0,0))
            self.assertEqual(spans[-1].p1,target)
            self.assertGreater(spans[0].h0[0],0)
            self.assertAlmostEqual(spans[0].h0[1],0,places=7)
            self.assertTrue(all(math.isfinite(v) for p in g.sample(spans) for v in p))
    def test_collinear_and_closed(self):
        self.assertEqual(g.tangent_arc_span((0,0),(1,0),(1,0)),g.line_span((0,0),(1,0)))
        with self.assertRaises(ValueError): g.tangent_arc_span((0,0),(1,0),(-1,0))
        with self.assertRaises(ValueError): g.line_span((0,0),(0,0))
        with self.assertRaises(ValueError): g.bezier_spec(g.line_span((0,0),(1,0))+g.line_span((1,0),(0,0)))
    def test_offset_origin(self):
        spec=g.bezier_spec(g.line_span((5,-2),(6,-3)))
        self.assertEqual(spec["points"][0]["co"],[0,0,0])
        self.assertEqual(spec["points"][-1]["co"],[1,-1,0])

if __name__ == "__main__":
    unittest.main()
