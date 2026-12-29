"""Category consolidation regressions in a disposable Blender profile library."""
import importlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

import bpy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT.parent))
pkg = importlib.import_module(ROOT.name)
pkg.register()
up = importlib.import_module(ROOT.name + ".user_profiles")
pp = importlib.import_module(ROOT.name + ".profile_presets")

OLD = [
    "Cornice / Crown", "Casing / Architrave", "Skirting / Baseboard",
    "Chair Rail", "Picture Rail", "Panel Moulding", "Door / Window Trim",
    "Classical Orders", "Cabinet / Furniture Mouldings", "Other",
]
NEW = [
    "Cornice & Ceiling", "Skirting & Baseboard", "Door & Window",
    "Wall & Panel", "Columns & Pilasters", "Cabinet & Furniture",
    "General & Custom",
]
EXPECTED = [NEW[0], NEW[2], NEW[1], NEW[3], NEW[3], NEW[3], NEW[2], NEW[4], NEW[5], NEW[6]]


class LibraryCategories(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.path = Path(self.tmp.name)
        self.settings = SimpleNamespace(user_profile_library_path=str(self.path),
            user_profile_category_filter=up.CATEGORY_ALL, user_profile_search="", user_profile_selected="")
        self.registry = self.path / up.LIBRARY_CONFIG_FILENAME

    def write_registry(self, categories):
        self.registry.write_text(json.dumps({"format":up.LIBRARY_FORMAT,
            "format_version":up.LIBRARY_FORMAT_VERSION,"categories":categories}), encoding="utf-8")

    def fixture(self, name, category):
        document = {"format":pp.PRESET_FORMAT, "format_version":2, "id":"id-"+name,
            "name":name,"description":"Fixture", "profile_type":"STATIC",
            "classification":{"category":category,"tags":["Test tag"]},
            "source":{"collection":"Test source","reference":"Ref-"+name},
            "geometry":{"dimensions":"2D","splines":[{"type":"POLY",
                "points":[{"co":[0,0,0,1]},{"co":[1,0,0,1]}]}]}}
        path = self.path / (name+".cpcprofile")
        path.write_text(json.dumps(document), encoding="utf-8")
        return path, document

    def names(self):
        return [row[1] for row in up.category_enum_items(self.settings, None)]

    def test_fresh_registry_exact_seven(self):
        up.refresh_library(self.settings)
        self.assertEqual(self.names(), [up.CATEGORY_ALL_LABEL,*NEW])
        self.assertEqual(json.loads(self.registry.read_text())["categories"], NEW)

    def test_all_legacy_profiles_are_found_without_rewriting(self):
        self.write_registry([*OLD,"My Specialty"])
        paths = [self.fixture("profile-"+str(i), category)[0] for i, category in enumerate(OLD)]
        old_bytes = {p:p.read_bytes() for p in [self.registry,*paths]}
        up.refresh_library(self.settings)
        self.assertEqual(self.names(), [up.CATEGORY_ALL_LABEL,*NEW,"My Specialty"])
        self.assertEqual(up.total_count(), 10)
        for i, p in enumerate(paths):
            m=up.metadata_for_identifier(self.settings,p.name)
            self.assertEqual(m["category"], EXPECTED[i])
            self.assertIn(OLD[i],m["tags"])
            self.assertIn("Test tag",m["tags"])
        for p, b in old_bytes.items():
            self.assertEqual(p.read_bytes(),b)

    def test_merged_filter_and_global_search(self):
        for i,c in enumerate(OLD):
            self.fixture("profile-"+str(i),c)
        up.refresh_library(self.settings)
        self.settings.user_profile_category_filter = NEW[3]
        self.assertEqual(up.visible_count(),10)
        self.assertEqual(len(up.rebuild_visible(self.settings)),3)
        self.settings.user_profile_search = "picture rail"
        entries = up.rebuild_visible(self.settings)
        self.assertEqual([item[0] for item in entries],["profile-4.cpcprofile"])
        self.settings.user_profile_category_filter = "Chair Rail"
        self.settings.user_profile_search = ""
        self.assertEqual(len(up.rebuild_visible(self.settings)),3)

    def test_custom_registry_subset_and_discovered_categories(self):
        self.write_registry(["Custom First", "Panel Moulding", "Custom Second"])
        self.fixture("new-custom","New Specialty")
        self.fixture("uncategorized","")
        up.refresh_library(self.settings)
        self.assertEqual(self.names(),[up.CATEGORY_ALL_LABEL,"Custom First",NEW[3],
                                       "Custom Second","New Specialty",up.CATEGORY_UNCATEGORIZED_LABEL])
        up.add_category(self.settings,"Lighting")
        self.assertIn("Lighting",self.names())
        up.refresh_library(self.settings)
        self.assertIn("Lighting",self.names())
        self.assertEqual(up.total_count(),2)

    def test_explicit_edit_writes_normalized_metadata_only(self):
        path, doc=self.fixture("legacy","Chair Rail")
        up.refresh_library(self.settings)
        m=up.metadata_for_identifier(self.settings,path.name)
        up.update_preset_metadata(self.settings,path.name,name=doc["name"],
            description=doc["description"],category=m["category"],tags=m["tags"],
            source_collection=m["source_collection"],source_reference=m["source_reference"])
        changed=json.loads(path.read_text())
        self.assertEqual(changed["classification"],{"category":NEW[3],"tags":["Test tag","Chair Rail"]})
        for key in ("geometry","id","source","format","format_version"):
            self.assertEqual(changed[key],doc[key] if key!="source" else
                {**doc[key],"url":"","license":""})

    def test_inherited_snapshot_keeps_overwrite_digest(self):
        path,doc=self.fixture("legacy","Classical Orders")
        up.refresh_library(self.settings)
        snapshot=pp.library_metadata_snapshot(doc)
        obj={"cpc_user_preset_id":doc["id"],up._LIBRARY_METADATA_KEY:json.dumps(snapshot)}
        inherited=up.metadata_for_save(obj,self.settings)
        self.assertEqual(inherited["category"],NEW[4])
        self.assertIn("Classical Orders",inherited["tags"])
        self.assertEqual(inherited["digest"],snapshot["digest"])
        self.assertIsNotNone(up.overwrite_candidate(obj,self.settings))
        self.assertEqual(json.loads(path.read_text()),doc)

    def test_new_save_uses_new_category_and_preserves_source(self):
        path, doc = self.fixture("legacy", "Casing / Architrave")
        settings = bpy.context.scene.cpc_settings
        settings.user_profile_library_path = str(self.path)
        try:
            up.refresh_library(settings)
            obj, _ = up.load_profile_preset(bpy.context, settings, path.name)
            try:
                result = up.save_profile_preset(obj, settings, "new-copy", pkg.EXTENSION_VERSION)
                saved = json.loads(Path(result["preset_path"]).read_text())
                self.assertEqual(saved["classification"]["category"], NEW[2])
                self.assertIn("Casing / Architrave", saved["classification"]["tags"])
                self.assertEqual(saved["provenance"]["derived_from"], doc["id"])
                self.assertEqual(json.loads(path.read_text()), doc)
            finally:
                bpy.data.objects.remove(obj, do_unlink=True)
        finally:
            with tempfile.TemporaryDirectory() as blank:
                settings.user_profile_library_path = blank

    def test_rename_merged_category_preserves_all_subtypes(self):
        self.write_registry(OLD)
        a,_=self.fixture("a","Chair Rail")
        b,_=self.fixture("b","Picture Rail")
        up.refresh_library(self.settings)
        name,count=up.rename_category(self.settings,NEW[3],"My Wall Profiles")
        self.assertEqual((name,count),("My Wall Profiles",2))
        up.refresh_library(self.settings)
        self.assertNotIn(NEW[3],self.names())
        for path,tag in [(a,"Chair Rail"),(b,"Picture Rail")]:
            classification=json.loads(path.read_text())["classification"]
            self.assertEqual(classification["category"],name)
            self.assertIn(tag,classification["tags"])

    def test_preview_details(self):
        _, doc = self.fixture("Crown","Chair Rail")
        def details():
            return up._preview_dimensions(doc)["details"]
        self.assertEqual(details(), ("Open",))
        doc["profile_type"]="PARAMETRIC"
        part=dict(architectural_component=dict(instance_id="shared"))
        doc["recipe"]=dict(records=[part,part,{}])
        self.assertEqual(details(), ("2 components","Open"))
        doc["recipe"]["records"].pop()
        doc["geometry"]["splines"][0]["cyclic"]=True
        self.assertEqual(details(), ("1 component","Closed"))
        doc["geometry"]["splines"].append(dict(type="POLY",points=[dict(co=[1,1,0,1])]))
        self.assertEqual(details(), ("1 component","Open + closed"))

    def test_visible_icon_size(self):
        from curve_profile_creator.ui import _library_icon_scale
        for width in (220,280,320,380,480,640):
            old=min(8.,max(6.,(width-140.)/20.))
            self.assertGreater(_library_icon_scale(width),old)
        self.assertLess(_library_icon_scale(300),_library_icon_scale(440))

    def test_library_detail_alignment(self):
        from curve_profile_creator.ui import _library_icon_scale, _library_detail_layout
        for width in (190,220,250,300,360,440,620):
            size = _library_icon_scale(width)
            for count in (3,4,5):
                line, inset = _library_detail_layout(size, count)
                self.assertGreater(line,0)
                self.assertGreaterEqual(inset,0)
                self.assertAlmostEqual(inset*2 + count*line, .9*size*(16./20.))
                self.assertLess(count*line+inset,size)

    def test_extension_units(self):
        from curve_profile_creator import dimension_tools as dt
        ctx = bpy.context
        settings = ctx.scene.cpc_settings
        addons = ctx.preferences.addons
        addon = addons.new()
        addon.module = pkg.__name__
        self.addCleanup(addons.remove, addon)
        prefs = addon.preferences
        self.assertIsNotNone(prefs)
        for owner in (settings, prefs):
            self.assertEqual([e.identifier for e in owner.bl_rna.properties['ui_tab'].enum_items],
                             ['BUILD', 'LIBRARY', 'SWEEP', 'ASSEMBLY'])
        self.assertEqual(prefs.library_units, 'VIEWPORT')
        self.addCleanup(setattr, settings, "measure_units", settings.measure_units)
        units = ctx.scene.unit_settings
        self.addCleanup(setattr,units,"system",units.system)
        self.addCleanup(setattr,units,"scale_length",units.scale_length)
        settings.measure_units = "CM"
        units.system = "METRIC"
        units.scale_length = 1.
        dims = dict(width=.3175, height=.01905, unit=None)
        for mode, expected in [('VIEWPORT',('31.750 cm','1.905 cm')),
                               ('MM',('317.50 mm','19.05 mm')),
                               ('INCH',('12.500″','0.750″')),
                               ('FRACTION',('12 1/2″','3/4″')),
                               ('ARCH',('1′ 1/2″','3/4″'))]:
            prefs.library_units = mode
            self.assertEqual(dt.library_size(ctx,dims),expected)
            self.assertEqual(settings.measure_units,'CM')
            self.assertEqual(dt.format_context(ctx,dims['width']),'31.750 cm')
        prefs.library_denominator = 4
        self.assertEqual(dt.library_size(ctx,dict(dims,height=.014))[1],'1/2″')
        prefs.library_units = 'MM'
        units.scale_length = .01
        self.assertEqual(dt.library_size(ctx,dict(dims,unit=1.))[0],'317.50 mm')
        self.assertEqual(dt.library_size(ctx,dict(dims,width=.3))[0],'3.00 mm')
        prefs.user_profile_library_path = str(self.path)
        self.assertEqual(settings.user_profile_library_path, str(self.path))

    def test_native_blender_category_dropdown(self):
        self.write_registry(OLD)
        self.fixture("wall","Chair Rail")
        self.fixture("door","Casing / Architrave")
        settings=bpy.context.scene.cpc_settings
        settings.user_profile_library_path=str(self.path)
        try:
            up.refresh_library(settings)
            settings.user_profile_category_filter=NEW[3]
            self.assertEqual(up.visible_count(),1)
            self.assertEqual(up.selected_metadata(settings)["name"],"wall")
            settings.user_profile_category_filter=NEW[2]
            self.assertEqual(up.visible_count(),1)
            self.assertEqual(up.selected_metadata(settings)["name"],"door")
        finally:
            # Switch to another disposable library rather than touching a
            # real library while the fixture is cleaned up.
            with tempfile.TemporaryDirectory() as blank:
                settings.user_profile_library_path=blank


if __name__=="__main__":
    suite=unittest.defaultTestLoader.loadTestsFromTestCase(LibraryCategories)
    result=unittest.TextTestRunner(verbosity=2).run(suite)
    pkg.unregister()
    if not result.wasSuccessful():
        raise SystemExit(1)
