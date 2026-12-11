"""Pure routing and direction-cycle regression tests."""
import importlib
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
