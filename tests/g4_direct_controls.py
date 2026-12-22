"""Pure routing and direction-cycle regression tests."""
import importlib
import math
import sys
import types
import unittest
from pathlib import Path

pkg=types.ModuleType("_cpc_test")
pkg.__path__=[str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__]=pkg
p=importlib.import_module(pkg.__name__+".placement_parameters")
r=importlib.import_module(pkg.__name__+".architectural_recipes")


class DirectControls(unittest.TestCase):
    def test_scotia(self):
        params=p.architectural_parameters("CLASSICAL_SCOTIA",{"scotia_mode":"OPTICAL"})
        for key,field in {"W":"width","H":"height","D":"scotia_p1_x","F":"scotia_p1_y",
                          "J":"scotia_p2_x","K":"scotia_p2_y","L":"scotia_start_tension",
                          "T":"scotia_end_tension"}.items():
            self.assertEqual(p.by_hotkey(params,key).field,field)
            self.assertEqual(len(p.by_hotkey_all(params,key)),1)
        self.assertEqual(p.by_hotkey(params,"J").semantic,"SIGNED_LENGTH")
        self.assertEqual(p.by_hotkey(params,"T").semantic,"FACTOR")

    def test_angle_controls_follow_length_controls(self):
        for ident in r.DIRECTIONAL_COMPONENTS:
            params=p.architectural_parameters(ident)
            for key,field in (("F","start_angle"),("J","end_angle")):
                fields=p.by_hotkey_all(params,key)
                self.assertGreaterEqual(len(fields),2,ident)
                self.assertEqual(fields[1].field,field,ident)
                self.assertEqual(fields[1].semantic,"ANGLE",ident)

    def test_custom_angle_starts_from_current_direction_and_accepts_signed_degrees(self):
        self.assertTrue(callable(getattr(r,"extension_angle",None)))
        self.assertTrue(callable(getattr(r,"edit_extension_angle",None)))
        params=r.normalize_parameters("LINE_PROFILE",{"start_direction":"NEG_X","end_direction":"TANGENT"})
        self.assertAlmostEqual(r.extension_angle("LINE_PROFILE",params,"start"),math.pi)
        self.assertAlmostEqual(r.extension_angle("LINE_PROFILE",params,"end"),0)
        edited=r.edit_extension_angle("LINE_PROFILE",params,"end",-math.pi/2)
        self.assertEqual(edited["end_direction"],"CUSTOM")
        self.assertTrue(edited["end_enabled"])
        self.assertEqual(edited["start_direction"],"NEG_X")
        self.assertAlmostEqual(edited["end_angle"],-math.pi/2)
        self.assertFalse(params["end_enabled"])

    def test_extensions(self):
        for ident in r.FILLET_PAIR_COMPONENTS:
            for equal in (True,False):
                params=p.architectural_parameters(ident,{"equal_fillets":equal})
                self.assertEqual(p.by_hotkey(params,"F").field,"fillet_a")
                self.assertEqual(p.by_hotkey(params,"J").field,"fillet_b")
        for ident in r.DIRECTIONAL_COMPONENTS-r.FILLET_PAIR_COMPONENTS:
            params=p.architectural_parameters(ident)
            self.assertEqual(p.by_hotkey(params,"F").field,"fascia")
            self.assertEqual(p.by_hotkey(params,"J").field,"fillet_a")
        for direction in r.DIRECTION_CYCLE:
            self.assertEqual(r.cycle_extension_direction(r.cycle_extension_direction(direction),True),direction)
        self.assertEqual(r.cycle_extension_direction("CUSTOM"),"NEG_X")

if __name__=="__main__":
    unittest.main()
