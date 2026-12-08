import importlib.util
import pathlib
import sys
import unittest
import xml.etree.ElementTree as ET


ADDON_PATH = pathlib.Path(__file__).parents[1] / "drill_template.py"
SPEC = importlib.util.spec_from_file_location("drill_template", ADDON_PATH)
addon = importlib.util.module_from_spec(SPEC)
sys.modules["bpy"] = None
SPEC.loader.exec_module(addon)


class LayoutTests(unittest.TestCase):
    def test_unit_scale_converts_100_by_50_mm(self):
        self.assertEqual(0.1 * addon.millimeters_per_blender_unit(1.0), 100.0)
        self.assertEqual(50 * addon.millimeters_per_blender_unit(0.001), 50.0)

    def test_rejects_invalid_unit_scale(self):
        for scale in (0.0, -1.0, float("inf")):
            with self.subTest(scale=scale), self.assertRaises(ValueError):
                addon.millimeters_per_blender_unit(scale)

    def test_a4_fit_does_not_scale_oversized_parts(self):
        self.assertTrue(addon.fits_a4(100, 50, "PORTRAIT", True))
        self.assertFalse(addon.fits_a4(200, 50, "PORTRAIT", False))

    def test_render_resolution_matches_a4_aspect_ratio(self):
        self.assertEqual(addon.render_resolution("PORTRAIT"), (4970, 7029))
        self.assertEqual(addon.render_resolution("LANDSCAPE"), (7029, 4970))
        self.assertAlmostEqual(4970 / 7029, 210 / 297)

    def test_orthographic_page_settings_match_a4(self):
        mm_per_bu = 1.0
        fit, scale = addon.orthographic_page_settings(4970, 7029, 210, 297, mm_per_bu)
        self.assertEqual(fit, "VERTICAL")
        self.assertAlmostEqual(scale, 297.0)
        fit, scale = addon.orthographic_page_settings(7029, 4970, 297, 210, mm_per_bu)
        self.assertEqual(fit, "HORIZONTAL")
        self.assertAlmostEqual(scale, 297.0)

    def test_resolve_view_layer(self):
        class Layer:
            pass

        class Layers:
            def __init__(self, items):
                self._items = items

            def __len__(self):
                return len(self._items)

            def __getitem__(self, index):
                return self._items[index]

        layer = Layer()
        self.assertIs(addon.resolve_view_layer(Layers([layer])), layer)
        self.assertIsNone(addon.resolve_view_layer(Layers([])))

    def test_primary_view_layer_index(self):
        self.assertEqual(addon.primary_view_layer_index(2, 1), 1)
        self.assertEqual(addon.primary_view_layer_index(2, None), 0)
        self.assertEqual(addon.primary_view_layer_index(0, None), None)
        self.assertEqual(addon.primary_view_layer_index(1, -1), 0)

    def test_ensure_freestyle_lineset(self):
        self.assertEqual(addon.ensure_freestyle_lineset(1), 0)
        self.assertIsNone(addon.ensure_freestyle_lineset(0))

    def test_freestyle_render_engine_order_by_blender_version(self):
        both = {"BLENDER_EEVEE", "BLENDER_EEVEE_NEXT", "CYCLES"}
        self.assertEqual(
            addon.freestyle_render_engine(both, (4, 2, 0)),
            "BLENDER_EEVEE_NEXT",
        )
        self.assertEqual(
            addon.freestyle_render_engine(both, (5, 2, 0)),
            "BLENDER_EEVEE",
        )
        legacy = {"BLENDER_EEVEE", "CYCLES"}
        self.assertEqual(addon.freestyle_render_engine(legacy, (4, 1, 0)), "BLENDER_EEVEE")

    def test_calibration_path_is_50_mm_in_physical_viewbox(self):
        svg = addon.normalize_svg(
            '<svg xmlns="http://www.w3.org/2000/svg" width="4960" height="7016"><path d="M0 0"/></svg>',
            210,
            297,
            True,
        )
        root = ET.fromstring(svg)
        self.assertEqual(root.attrib["width"], "210mm")
        self.assertEqual(root.attrib["height"], "297mm")
        namespace = {"svg": "http://www.w3.org/2000/svg"}
        calibration = root.find("svg:g[@id='calibration-line']/svg:path", namespace)
        attrs = calibration.attrib["d"].split()
        x1 = float(attrs[1].split(",")[0])
        x2 = float(attrs[3].split(",")[0])
        self.assertAlmostEqual((x2 - x1) * 210 / 4960, 50.0, places=3)

    def test_rejects_svg_without_outline_paths(self):
        with self.assertRaisesRegex(ValueError, "輪郭線"):
            addon.normalize_svg(
                '<svg xmlns="http://www.w3.org/2000/svg" width="4960" height="7016"/>',
                210,
                297,
                False,
            )


if __name__ == "__main__":
    unittest.main()
