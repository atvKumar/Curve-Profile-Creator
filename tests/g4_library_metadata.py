"""Pure metadata/provenance regressions; run without Blender."""
import importlib
import sys
import types
import unittest
from pathlib import Path

pkg=types.ModuleType("_cpc_test")
pkg.__path__=[str(Path(__file__).resolve().parents[1])]
sys.modules[pkg.__name__]=pkg
p=importlib.import_module(pkg.__name__+".profile_presets")


class LibraryMetadata(unittest.TestCase):
    def setUp(self):
        self.old={"id":"preset-old","name":"KB244","description":"Reference profile",
                  "classification":{"category":"Cabinet / Furniture Mouldings","tags":["trim","cabinet"]},
                  "source":{"collection":"Kuiken","reference":"KB244","url":"https://example.com","license":"note"}}

    def test_snapshot_and_new_identity(self):
        snapshot=p.library_metadata_snapshot(self.old)
        self.assertEqual(snapshot["category"],"Cabinet / Furniture Mouldings")
        self.assertEqual(snapshot["source_collection"],"Kuiken")
        self.assertEqual(snapshot["source_reference"],"KB244")
        self.assertEqual(snapshot["source_url"],"https://example.com")
        self.assertEqual(snapshot["source_license"],"note")
        self.assertEqual(snapshot["tags"],["trim","cabinet"])
        self.assertEqual(snapshot["revision"],1)
        identity,provenance=p.next_preset_identity(snapshot)
        self.assertNotEqual(identity,self.old["id"])
        self.assertEqual(provenance,{"revision":2,"derived_from":"preset-old"})
        self.assertNotIn("provenance",self.old)
        follow=p.library_metadata_snapshot(dict(self.old,id=identity,provenance=provenance))
        self.assertEqual(p.next_preset_identity(follow)[1],{"revision":3,"derived_from":identity})

    def test_overwrite(self):
        source=dict(self.old,provenance={"revision":3,"derived_from":"root"})
        snapshot=p.library_metadata_snapshot(source)
        identity,provenance=p.next_preset_identity(snapshot,overwrite_document=source)
        self.assertEqual(identity,"preset-old")
        self.assertEqual(provenance,{"revision":4,"derived_from":"root"})
        with self.assertRaises(p.PresetFormatError):
            p.next_preset_identity(snapshot,overwrite_document=dict(source,id="another"))

    def test_unsourced_and_legacy(self):
        self.assertEqual(p.next_preset_identity({})[1],{"revision":1})
        self.assertEqual(p.library_metadata_snapshot({})["revision"],1)
        self.assertEqual(p.preset_provenance({"provenance":{"revision":"bad"}})["revision"],1)

if __name__=="__main__":
    unittest.main()
