"""Pure G6 sampling regression checks; python tests/test_profile_sampling.py."""
import importlib.util
from pathlib import Path
import unittest
import math

ROOT=Path(__file__).resolve().parent
if ROOT.name=='tests':
    ROOT=ROOT.parent
spec=importlib.util.spec_from_file_location('profile_sampling',ROOT/'profile_sampling.py')
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

LINE=((0.,0.,0.),(.2,0.,0.),(.8,0.,0.),(1.,0.,0.))
K=4*(math.sqrt(2)-1)/3
ARC=((1.,0.,0.),(1.,K,0.),(K,1.,0.),(0.,1.,0.))


class Sampling(unittest.TestCase):
    def test_straight_default_and_override(self):
        for q in (1,6,24):
            self.assertEqual(m.sample_span(LINE,q),[LINE[0],LINE[-1]])
        points=m.sample_span(LINE,6,8)
        self.assertEqual(len(points),9)
        self.assertEqual(points[1],(.125,0.,0.))
        self.assertEqual(points[-1],LINE[-1])

    def test_adaptive_monotonic_quality(self):
        points=[m.sample_span(ARC,q) for q in range(1,25)]
        self.assertTrue(all(len(a)<=len(b) for a,b in zip(points,points[1:])))
        self.assertGreater(len(points[-1]),len(points[0]))
        for pp in points:
            self.assertEqual(pp[0],ARC[0]);self.assertEqual(pp[-1],ARC[-1])

    def test_fixed_arc_and_direction(self):
        p=m.sample_span(ARC,6,7)
        self.assertEqual(len(p),8)
        rev=m.sample_span(tuple(reversed(ARC)),6,7)
        for a,b in zip(p,reversed(rev)):
            self.assertLess(math.dist(a,b),1e-12)

    def test_flatness_and_scale_invariance(self):
        for quality in (2,6,12):
            p=m.sample_span(ARC,quality)
            size=sum(math.dist(a,b) for a,b in zip(ARC,ARC[1:]))
            tolerance=size*.08/(quality*quality)
            for i in range(1001):
                exact=m._split(ARC,i/1000)[0][-1]
                self.assertLessEqual(min(m._distance_segment(exact,a,b) for a,b in zip(p,p[1:])),tolerance+1e-10)
            big=tuple(tuple(x*100 for x in v) for v in ARC)
            self.assertEqual(len(p),len(m.sample_span(big,quality)))

    def test_do_not_collapse_backtracking(self):
        self.assertFalse(m.is_straight(((0.,0.,0.),(2.,0.,0.),(-1.,0.,0.),(1.,0.,0.))))
        self.assertFalse(m.is_straight(((0.,0.,0.),(0.,1.,0.),(1.,1.,0.),(0.,0.,0.))))

    def test_invalid_and_degenerate(self):
        with self.assertRaises(ValueError):m.sample_span(((0.,0.,0.),)*4,6)
        with self.assertRaises(ValueError):m.sample_span(((float('nan'),0.,0.),)*4,6)


if __name__=='__main__':
    unittest.main()
