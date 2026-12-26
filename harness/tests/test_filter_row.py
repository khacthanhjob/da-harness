import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, check_page  # noqa: E402
from filter_row import arrange, filter_kind  # noqa: E402
from project_config import ProjectConfig  # noqa: E402
from sync_layout import Item  # noqa: E402


def objects(group, **values):
    return {group: [{"properties": {k: {"expr": {"Literal": {"Value": v}}} for k, v in values.items()}}]}


class FilterRowTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.items = []

    def add(self, name, kind, x, width, y=12, height=72, field="A.x", order=None):
        position = {"x": x, "y": y, "width": width, "height": height}
        if order is not None:
            position["tabOrder"] = order
        path = self.dir / f"{name}.json"
        path.write_text(json.dumps({"position": position, "visual": {
            "visualType": kind, "query": {"queryState": {"Values": {"projections": [{"queryRef": field}]}}}}}))
        self.items.append(Item(path))
        return self.items[-1]

    def xs(self, *items):
        return [i.position["x"] for i in items]

    def test_kinds(self):
        self.assertEqual(filter_kind("slicer", objects("data", mode="'Dropdown'"), "A.x"), "dropdown")
        self.assertEqual(filter_kind("slicer", objects("data", startDate="datetime'2026-01-01T00:00:00'"), "A.x"), "date")
        self.assertEqual(filter_kind("slicer", objects("data", mode="'Relative'"), "A.x"), "date")
        self.assertEqual(filter_kind("slicer", objects("data", mode="'Dropdown'"), "Date.Month", "Date"), "date")
        self.assertEqual(filter_kind("slicer", objects("data", startDate="5D"), "A.x"), "dropdown")
        self.assertEqual(filter_kind("slicer", objects("general", orientation="1D"), "A.x"), "button")
        self.assertEqual(filter_kind("advancedSlicerVisual", {}, "A.x"), "button")

    def test_order_and_right_corner(self):
        date = self.add("d", "slicer", 174, 270, field="Date.Date", order=1)
        drop = self.add("s", "slicer", 460, 168, order=2)
        button = self.add("b", "advancedSlicerVisual", 660, 500, order=3)
        self.add("line", "cardVisual", 24, 500, y=78, height=20, field="KPI.Updated")
        self.add("chart", "lineChart", 24, 800, y=116)
        for _ in range(2):  # the second run changes nothing
            self.assertIsNone(arrange(1920, self.items, 16, 24, "Date", {"KPI.Updated"}))
            self.assertEqual(self.xs(button, drop, date), [174, 706, 1626])
            self.assertEqual([i.position["tabOrder"] for i in (button, drop, date)], [1, 2, 3])

    def test_navigation_goes_before_the_date(self):
        date = self.add("d", "slicer", 174, 270, field="Date.Date")
        drops = [self.add(f"s{n}", "slicer", 460 + n * 184, 168) for n in range(5)]
        navigation = self.add("n", "pageNavigator", 1396, 500, y=22, height=52)
        self.add("chart", "lineChart", 24, 800, y=116)
        self.assertIsNone(arrange(1920, self.items, 16, 24, "Date"))
        self.assertEqual(self.xs(*drops, navigation, date), [174, 358, 542, 726, 910, 1102, 1626])

    def test_left_alone(self):
        date = self.add("d", "slicer", 174, 270, field="Date.Date")
        wide = self.add("w", "advancedSlicerVisual", 460, 1450)
        below = self.add("below", "slicer", 24, 100, y=300, field="Date.Date")
        self.add("chart", "lineChart", 24, 800, y=116)
        self.assertIn("không đủ chỗ", arrange(1920, self.items, 16, 24, "Date"))
        self.assertEqual(self.xs(date, wide, below), [174, 460, 24])
        wide.position["width"] = 200
        self.items.append(self.add("title", "textbox", 1500, 300))
        self.assertIn("textbox", arrange(1920, self.items, 16, 24, "Date"))
        self.assertEqual(self.xs(date, wide), [174, 460])

    def test_check(self):
        def codes(*filters):
            visuals = [Visual(kind, x, 0, width, 84, None, filter_field=field, filter_kind=found)
                       for kind, x, width, field, found in filters]
            visuals.append(Visual("cardVisual", 0, 116, 100, 50, None))
            config = ProjectConfig({"dateColumn": "'Date'[Date]"})
            return [code for _, code, _ in check_page(Page("P", 1920, 900, visuals), config)]
        date, drop, button = ("Date.Date", "dropdown"), ("A.x", "dropdown"), ("A.y", "button")
        self.assertEqual(codes(("slicer", 174, 200, *button), ("slicer", 390, 168, *drop), ("slicer", 1626, 270, *date)), [])
        self.assertEqual(codes(("slicer", 174, 270, *date), ("slicer", 460, 168, *drop)), ["L9"])
        self.assertEqual(codes(("slicer", 174, 168, *drop), ("slicer", 390, 200, *button)), ["L9"])
        self.assertEqual(codes(("slicer", 174, 168, *drop)), [])


if __name__ == "__main__":
    unittest.main()
