import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, check_consistency  # noqa: E402
from project_config import ProjectConfig  # noqa: E402
from report_fonts import Text, font_name, load_themes, visual_texts  # noqa: E402
from sync_layout import literal  # noqa: E402

CUSTOM = {
    "textClasses": {"title": {"fontFace": "Georgia"}, "label": {"fontFace": "Arial"}},
    "visualStyles": {"lineChart": {"*": {"title": [{"fontSize": 12}], "legend": [{"show": False}],
                                           "y2Axis": [{"show": False}]}}},
}
BASE = {"visualStyles": {"*": {"*": {"title": [{"fontSize": 15}], "categoryAxis": [{"fontSize": 10}]}}}}


def props(**values):
    return [{"properties": {name: literal(value) for name, value in values.items()}}]


class ReportFontsTest(unittest.TestCase):
    def test_visual_then_custom_then_base_theme(self):
        texts = visual_texts("lineChart", {"valueAxis": props(show=False, fontSize=30)}, {}, [CUSTOM, BASE])
        self.assertEqual(texts, {Text("chartTitle", 12, "Georgia"), Text("chartText", 10, "Arial")})
        own = visual_texts("lineChart", {}, {"title": props(fontSize=20)}, [CUSTOM, BASE])
        self.assertIn(Text("chartTitle", 20, "Georgia"), own)
        self.assertIn(Text("chartTitle", 15, None), visual_texts("tableEx", {}, {}, [BASE]))

    def test_font_name(self):
        self.assertEqual(font_name("'Segoe UI Semibold', helvetica, sans-serif"), "Segoe UI")

    def test_load_themes(self):
        files = {"Report/StaticResources/A/One.json": b'{"name": 1}', "Report/StaticResources/B/Two.json": b'{"name": 2}'}
        names = {"customTheme": {"name": "Two.json"}, "baseTheme": {"name": "One"}}
        self.assertEqual([t["name"] for t in load_themes(names, files, files.get)], [2, 1])

    def test_checker(self):
        def found(*texts, **settings):
            visual = Visual("lineChart", 0, 0, 10, 10, "A", texts=list(texts))
            return [code for _, code, _ in check_consistency([Page("P", 1920, 900, [visual])], ProjectConfig(settings))]

        title, content = Text("chartTitle", 12.0, "Georgia"), Text("chartText", 11.0, "Arial")
        self.assertEqual(found(title, content), [])
        self.assertEqual(found(title, Text("chartTitle", 15.0, "Georgia")), ["F1"])
        self.assertEqual(found(Text("chartTitle", 15.0, "Georgia")), ["F1"])
        self.assertEqual(found(Text("chartTitle", 15.0, "Georgia"), fontSizes={"chartTitle": None}), [])
        self.assertEqual(found(content, Text("tableText", 11.0, "Georgia")), ["F3"])
        self.assertEqual(found(title, content, fontFamily="Arial"), ["F3"])
        self.assertEqual(found(title, content, fontFamily="Arial", titleFontFamily="Georgia"), [])
        self.assertEqual(found(Text("cardValue", 24.0, "Arial"), Text("cardValue", 32.0, "Arial")), [])


if __name__ == "__main__":
    unittest.main()
