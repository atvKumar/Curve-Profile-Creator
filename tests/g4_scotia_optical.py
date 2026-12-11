"""Pure kernel and recipe checks; python tests/g4_scotia_optical.py."""
import importlib
import math
from pathlib import Path
import sys
import types
import unittest

pkg=types.ModuleType("_cpc_test")
pkg.__path__=[str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__]=pkg
s=importlib.import_module(pkg.__name__+".scotia_geometry")
r=importlib.import_module(pkg.__name__+".architectural_recipes")


class OpticalScotia(unittest.TestCase):
    def assertVec(self,a,b,eps=1e-8):
        self.assertLess(math.dist(a,b),eps)

    def test_default_c2(self):
        p,spans,h=s.solve(.03,.0075,{"scotia_mode":"OPTICAL"})
        self.assertEqual(len(spans),3)
        self.assertVec(spans[0][0],(0,0))
        self.assertVec(spans[0][-1],(.00321,.00087))
        self.assertVec(spans[1][-1],(-.0027,.02652))
        self.assertVec(spans[-1][-1],(-.0075,.03))
        self.assertEqual(s.shape_warning(spans,.03,200),"")
        for i in range(2):
            a,b,c,d=spans[i]
            e,f,g,j=spans[i+1]
            self.assertVec(d,e)
            self.assertVec(s.mul(s.sub(d,c),3/h[i]),s.mul(s.sub(f,e),3/h[i+1]))
            self.assertVec(s.mul(s.add(s.sub(d,s.mul(c,2)),b),6/h[i]**2),
                           s.mul(s.add(s.sub(g,s.mul(f,2)),e),6/h[i+1]**2),1e-7)

    def test_scale_and_order(self):
        p=r.normalize_parameters("CLASSICAL_SCOTIA",{"scotia_mode":"OPTICAL","height":.03})
        q=r.scale_length_parameters("CLASSICAL_SCOTIA",p,2)
        for key in s.COORD_KEYS:
            self.assertAlmostEqual(q[key],p[key]*2)
        for key in s.TENSION_KEYS:
            self.assertEqual(q[key],p[key])
        options,spans,_=s.solve(.03,.0075,{"scotia_mode":"OPTICAL","scotia_p1_y":.00003,"scotia_p2_x":-.008})
        self.assertAlmostEqual(options["scotia_p1_y"],.00003)
        self.assertLess(options["scotia_p2_x"],0)
        self.assertTrue(all(math.isfinite(x) for span in spans for point in span for x in point))
        options=s.normalize(.03,{"scotia_p1_y":.03,"scotia_p2_y":0})
        self.assertTrue(0<options["scotia_p1_y"]<options["scotia_p2_y"]<.03)

    def test_classical_and_new_recipe(self):
        old=r.layout_recipe("CLASSICAL_SCOTIA")
        explicit=r.layout_recipe("CLASSICAL_SCOTIA",{"scotia_mode":"CLASSICAL"})
        self.assertEqual(old[0].geometry,explicit[0].geometry)
        self.assertEqual(len(old[0].geometry.segments),2)
        new=r.layout_recipe("CLASSICAL_SCOTIA",{"scotia_mode":"OPTICAL"})
        self.assertEqual(len(new),1)
        self.assertEqual(len(new[0].geometry.segments),3)
        self.assertEqual(new[0].geometry.parameters["scotia_mode"],"OPTICAL")
        self.assertEqual(new[0].geometry.construction,"SCOTIA_OPTICAL_C2")

if __name__=="__main__":
    unittest.main()
