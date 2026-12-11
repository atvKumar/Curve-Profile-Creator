"""Pure geometry and migration regression checks; run outside Blender."""
import copy
import importlib
import math
from pathlib import Path
import sys
import types
import unittest

pkg=types.ModuleType("_cpc_test")
pkg.__path__=[str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__]=pkg
r=importlib.import_module(pkg.__name__+".architectural_recipes")
s=importlib.import_module(pkg.__name__+".semantic_paths")
p=importlib.import_module(pkg.__name__+".profile_presets")
placement=importlib.import_module(pkg.__name__+".placement_parameters")

class Integrated(unittest.TestCase):
    def check(self,ident,params):
        items=r.layout_recipe(ident,params)
        self.assertEqual(len(items),1)
        segs=items[0].geometry.segments
        self.assertTrue(segs)
        for a,b in zip(segs,segs[1:]):
            self.assertEqual(a.p1,b.p0)
        self.assertTrue(all(math.isfinite(x) for q in segs for z in (q.p0,q.h0,q.h1,q.p1) for x in z))
        return segs
    def test_extensions(self):
        for ident in s.EXTENSION_IDS:
            bare=self.check(ident,{})
            for side in ("NEG_X","POS_X","NEG_Y","POS_Y","TANGENT","CUSTOM"):
                segs=self.check(ident,{"start_enabled":True,"end_enabled":True,"start_direction":side,"end_direction":side})
                self.assertEqual(len(segs),len(bare)+2)
    def test_bead(self):
        for mode in ("NONE","START","END","BOTH"):
            self.check("QUIRK_BEAD",{"quirk_mode":mode})
    def test_equal_quirks(self):
        legacy={"quirk_start_width":.003,"quirk_end_width":.006,
                "quirk_start_depth":.002,"quirk_end_depth":.004}
        old=r.normalize_parameters("QUIRK_BEAD",legacy)
        self.assertFalse(old["equal_quirks"])
        self.assertEqual(old["quirk_end_width"],.006)
        self.assertEqual(old["quirk_end_depth"],.004)
        linked=r.normalize_parameters("QUIRK_BEAD",dict(legacy,equal_quirks=True))
        for key in ("width","depth"):
            self.assertEqual(linked["quirk_start_"+key],linked["quirk_end_"+key])
        linked=s.edit(linked,"quirk_start_width",.007)
        linked=s.edit(linked,"quirk_end_depth",.005)
        self.assertEqual(linked["quirk_end_width"],.007)
        self.assertEqual(linked["quirk_start_depth"],.005)
        segs=self.check("QUIRK_BEAD",linked)
        self.assertAlmostEqual(segs[-1].p1[1],linked["width"]+.014)
        scaled=r.scale_length_parameters("QUIRK_BEAD",linked,2.)
        self.assertEqual(scaled["quirk_end_width"],.014)
        self.assertEqual(scaled["quirk_end_depth"],.010)
        self.assertEqual({x.hotkey for x in placement.architectural_parameters("QUIRK_BEAD",linked)},{"W","D","F","J"})
        unlinked=r.normalize_parameters("QUIRK_BEAD",dict(linked,equal_quirks=False))
        unlinked=s.edit(unlinked,"quirk_end_width",.009)
        self.assertEqual(unlinked["quirk_start_width"],.007)
        self.assertEqual(unlinked["quirk_end_width"],.009)
        self.assertEqual({x.hotkey for x in placement.architectural_parameters("QUIRK_BEAD",unlinked)},{"W","D","F","J","H","T"})

    def test_step(self):
        for mode in ("NONE","SQUARE","ROUND","OVOLO"):
            params=r.normalize_parameters("STEP_PROFILE",{"step_count":4,"equal_steps":False,"nose_mode":mode,"step_index":3})
            params=s.edit(params,"step_tread",.031)
            params=s.edit(params,"step_rise",.019)
            segs=self.check("STEP_PROFILE",params)
            self.assertAlmostEqual(segs[-1].p1[0],.091)
            self.assertAlmostEqual(segs[-1].p1[1],.064)
            scaled=r.scale_length_parameters("STEP_PROFILE",params,2.)
            self.assertAlmostEqual(s.step_size(scaled,3)[0],.062)
    def test_complete_step_terminations(self):
        for n in (1,2,5,64):
            for mode in ("NONE","SQUARE","ROUND","OVOLO"):
                segs=self.check("STEP_PROFILE",{"step_count":n,"tread1":.020,"rise1":.015,"nose_mode":mode})
                self.assertEqual(segs[0].p0,(0.,0.))
                self.assertAlmostEqual(segs[0].p1[0],0.)
                self.assertGreater(segs[0].p1[1],0.)
                self.assertAlmostEqual(segs[-1].p0[1],n*.015)
                self.assertAlmostEqual(segs[-1].p1[1],n*.015)
                self.assertAlmostEqual(segs[-1].p1[0]-segs[-1].p0[0],.020)
                self.assertAlmostEqual(segs[-1].p1[0],n*.020)
                if mode=="NONE":
                    self.assertEqual(len(segs),2*n)
                    for i in range(n):
                        self.assertAlmostEqual(segs[2*i].p1[0],segs[2*i].p0[0])
                        self.assertAlmostEqual(segs[2*i+1].p1[1],segs[2*i+1].p0[1])

    def test_migration(self):
        old=[{"id":"a","primitive_id":"LINE","parameters":{"width":.03},
              "matrix_profile":[[1,0,0,0],[0,1,0,0],[0,0,1,0],[0,0,0,1]],
              "junctions":{"start":"j","end":""}}]
        untouched=copy.deepcopy(old)
        for version in (11,12):
            migrated=p.migrate_recipe_records(old,version)
            self.assertEqual(old,untouched)
            self.assertEqual(migrated[0]["id"],"a")
            self.assertEqual(migrated[0]["junctions"],old[0]["junctions"])
            self.assertEqual(migrated,p.migrate_recipe_records(migrated,13))
        with self.assertRaises(p.PresetFormatError): p.migrate_recipe_records(old,14)

if __name__=="__main__": unittest.main()
