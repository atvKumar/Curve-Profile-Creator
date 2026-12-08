"""Pure XY continuation tests."""
import importlib.util
import math
from pathlib import Path
import unittest
spec=importlib.util.spec_from_file_location("tangent_repeat",Path(__file__).resolve().parents[1]/"tangent_repeat.py")
m=importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

class RepeatMath(unittest.TestCase):
    def test_directions(self):
        for a in (0,.3,math.pi,-2.4):
            for b in (0,math.pi/2,-math.pi,1.3):
                angle=m.continuation_angle((math.cos(a),math.sin(a),0),(math.cos(b),math.sin(b),0))
                self.assertAlmostEqual(math.cos(a+angle),math.cos(b))
                self.assertAlmostEqual(math.sin(a+angle),math.sin(b))
    def test_invalid(self):
        for a in ((0,0,0),(1,0,1),(float("nan"),0,0)):
            with self.assertRaises(ValueError):
                m.continuation_angle(a,(1,0,0))
if __name__=="__main__":
    unittest.main()
