"""Clipboard dimensions use inches by default, explicit metric units when supplied."""
import unittest
import interaction_units as units


class RectangleDimensions(unittest.TestCase):
    def test_catalogue_fractional_inches(self):
        self.assertTrue(callable(getattr(units,"parse_rectangle_size",None)))
        x,y=units.parse_rectangle_size("Size: 5/8″ x 13/16″.")
        self.assertAlmostEqual(x,.015875)
        self.assertAlmostEqual(y,.0206375)

    def test_mixed_unicode_and_word_units(self):
        self.assertTrue(callable(getattr(units,"parse_rectangle_size",None)))
        x,y=units.parse_rectangle_size("1½ inches × 2-1/4 in")
        self.assertAlmostEqual(x,.0381)
        self.assertAlmostEqual(y,.05715)

    def test_shared_metric_suffix_and_mixed_units(self):
        self.assertTrue(callable(getattr(units,"parse_rectangle_size",None)))
        self.assertEqual(units.parse_rectangle_size("15 x 20 mm"),(.015,.02))
        x,y=units.parse_rectangle_size("2 cm x 1 inch")
        self.assertAlmostEqual(x,.02)
        self.assertAlmostEqual(y,.0254)

    def test_invalid_sizes_rejected(self):
        self.assertTrue(callable(getattr(units,"parse_rectangle_size",None)))
        for raw in ("1 x 0","-1 x 2","1/0 x 2","1 x 2 x 3","nan x 2",""):
            with self.subTest(raw=raw):
                with self.assertRaises(ValueError): units.parse_rectangle_size(raw)


if __name__=="__main__":
    unittest.main()
