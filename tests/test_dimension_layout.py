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

    def test_free_label_prefers_upper_right(self):
        p=self.plan((150,150),(1,0),[[(120,150),(180,150)]],(60,30),(0,0,400,400))
        self.assertIsNotNone(p)
        self.assertGreater((p.box[0]+p.box[2])/2,150)
        self.assertGreater((p.box[1]+p.box[3])/2,150)

    def test_small_zoom_keeps_previous_relative_position(self):
        view=(0,0,500,500)
        p=self.plan((200,200),(1,0),[[(160,200),(240,200)]],(70,30),view)
        self.assertIsNotNone(p)
        q=self.plan((203,205),(1,0),[[(153,205),(253,205)]],(70,30),view,previous=p)
        self.assertIsNotNone(q)
        self.assertAlmostEqual(q.box[0]-p.box[0],3,places=5)
        self.assertAlmostEqual(q.box[1]-p.box[1],5,places=5)
        self.assertEqual(q.crossings,0)

    def test_boundary_hysteresis_keeps_clear_label(self):
        paths=[[(160,200),(240,200)]]
        view=(0,0,500,500)
        p=self.plan((200,200),(1,0),paths,(70,30),view)
        x,y,X,Y=p.box
        # Obstacle approaches the top edge to within 4 px; it has not
        # reached the label or its leader. Do not bounce to another side.
        q=self.plan((200,200),(1,0),paths+[[(x,Y+4),(X,Y+4)]],(70,30),view,previous=p)
        for a,b in zip(q.box,p.box):self.assertAlmostEqual(a,b,places=7)
        self.assertEqual(q.crossings,0)

    def test_prior_location_is_rejected_when_obstructed(self):
        view=(0,0,500,500)
        paths=[[(160,200),(240,200)]]
        p=self.plan((200,200),(1,0),paths,(70,30),view)
        self.assertIsNotNone(p)
        x,y,X,Y=p.box
        obstacle=[(x-20,(y+Y)/2),(X+20,(y+Y)/2)]
        q=self.plan((200,200),(1,0),paths+[obstacle],(70,30),view,previous=p)
        self.assertIsNotNone(q)
        self.assertNotEqual(q.box,p.box)
        self.assertEqual(q.crossings,0)

    def test_header_safe_top_reserves_real_header_and_default_padding(self):
        self.assertEqual(layout.header_safe_top((0,0,800,600),[],14,64),536)
        self.assertEqual(layout.header_safe_top((100,100,800,600),[(100,600,800,100)],14,64),486)
        self.assertEqual(layout.header_safe_top((100,100,800,600),[(100,100,800,30)],14,64),536)

    def test_width_ruler_is_parallel_and_has_witness_lines(self):
        p=layout.place_ruler([((100,200),(220,200),(0,1))],(60,14),(0,0,400,400),
                             [[(100,200),(220,200)]],scale=1.)
        self.assertIsNotNone(p)
        a,b=p.line
        self.assertAlmostEqual(b[0]-a[0],120)
        self.assertAlmostEqual(a[1],b[1])
        self.assertGreater(a[1],200)
        self.assertEqual(p.witness[0][0],(100,200))
        self.assertGreater(p.box[1],a[1])

    def test_ruler_chooses_alternate_edge_when_top_is_clipped(self):
        edges=[((100,380),(220,380),(0,1)),((100,280),(220,280),(0,-1))]
        p=layout.place_ruler(edges,(60,14),(0,0,400,400),[],scale=1.)
        self.assertIsNotNone(p)
        self.assertEqual(p.side,1)
        self.assertLess(p.line[0][1],280)

    def test_junction_arc_joins_projected_tangent_rays(self):
        p=layout.place_angle((150,150),(1,0),(0,1),(50,14),(0,0,400,400),[],scale=1.)
        self.assertIsNotNone(p)
        self.assertAlmostEqual(p.arc[0][1],150,places=6)
        self.assertAlmostEqual(p.arc[-1][0],150,places=6)
        self.assertGreater(p.arc[0][0],150)
        self.assertGreater(p.arc[-1][1],150)
        self.assertGreater(len(p.arc),3)

    def test_zero_angle_marker_is_visible(self):
        p=layout.place_angle((150,150),(1,0),(1,0),(50,14),(0,0,400,400),[[(20,150),(380,150)]],scale=1.)
        self.assertIsNotNone(p)
        self.assertGreater(len(p.arc),1)
        self.assertGreater(abs(p.arc[-1][1]-p.arc[0][1]),0)

    def test_no_room_returns_none_not_clipped_text(self):
        p=self.plan((10,10),(1,0),[[(0,10),(20,10)]],(80,25),(0,0,40,40))
        self.assertIsNone(p)


if __name__=="__main__":unittest.main()
