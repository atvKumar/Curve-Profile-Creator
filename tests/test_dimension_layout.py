"""Screen-space annotation placement independent of Blender's GPU."""
import importlib.util
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("dimension_layout", ROOT/"dimension_layout.py")
# Red phase: missing layout module is a failed feature contract.
layout=None
if Path(spec.origin).is_file():
    layout=importlib.util.module_from_spec(spec);sys.modules[spec.name]=layout;spec.loader.exec_module(layout)


class OutsidePlacement(unittest.TestCase):
    def plan(self,*args,**kw):
        self.assertIsNotNone(layout,"Outside callout placement not implemented")
        return layout.place_callout(*args,**kw)

    def test_closed_chain_chooses_outside_not_inward_preference(self):
        paths=[[(50,100),(150,100)],[(150,100),(150,200)],
               [(150,200),(50,200)],[(50,200),(50,100)]]
        p=self.plan((100,100),(1,0),paths,(60,30),(0,0,300,300),preferred=(0,1))
        self.assertIsNotNone(p)
        self.assertLess(p.box[3],100)  # entire label below connected rectangle
        self.assertTrue(p.outside)
        self.assertEqual(p.crossings,0)

    def test_mirrored_closed_chain_goes_to_other_side(self):
        paths=[[(50,200),(150,200)],[(150,200),(150,100)],
               [(150,100),(50,100)],[(50,100),(50,200)]]
        p=self.plan((100,200),(1,0),paths,(60,30),(0,0,300,300),preferred=(0,-1))
        self.assertIsNotNone(p)
        self.assertGreater(p.box[1],200)
        self.assertTrue(p.outside)
        self.assertEqual(p.crossings,0)

    def test_reserved_hud_and_viewport_edges_avoid_overlap(self):
        paths=[[(20,18),(100,18)],[(100,18),(100,95)]]
        p=self.plan((60,18),(1,0),paths,(60,24),(0,0,160,120),
                    preferred=(0,-1),reserved=[(5,56,80,116)])
        self.assertIsNotNone(p)
        x,y,X,Y=p.box
        self.assertGreaterEqual(x,0);self.assertGreaterEqual(y,0)
        self.assertLessEqual(X,160);self.assertLessEqual(Y,120)
        self.assertFalse(x<80 and X>5 and y<116 and Y>56)
        self.assertEqual(p.crossings,0)

    def test_zoomed_long_segment_still_has_visible_anchor(self):
        self.assertIsNotNone(layout)
        anchor,tangent=layout.anchor_on_paths([[(-100,50),(200,50)]],(0,0,100,100))
        self.assertAlmostEqual(anchor[0],50)
        self.assertAlmostEqual(anchor[1],50)
        self.assertEqual(tangent,(1.,0.))

    def test_no_room_returns_none_not_clipped_text(self):
        p=self.plan((10,10),(1,0),[[(0,10),(20,10)]],(80,25),(0,0,40,40))
        self.assertIsNone(p)


if __name__=="__main__":unittest.main()
