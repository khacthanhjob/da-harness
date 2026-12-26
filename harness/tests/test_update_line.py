import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, split_update_lines  # noqa: E402
from project_config import ConfigError, ProjectConfig  # noqa: E402
from sync_layout import sync_page  # noqa: E402
from update_line import place_line, plan_measures  # noqa: E402

MODEL = {
    "measures": [{"tableName": "KPI", "name": "Old"}],
    "columns": [{"tableName": "A", "name": "Day", "dataType": "DateTime"},
                {"tableName": "B", "name": "Key", "dataType": "Int64"}],
}
LINES = [{"measure": "KPI.All", "dates": ["A[Day]", "'B'[Key]"]}, {"measure": "KPI.Old", "pages": ["Trang B"]}]


def config(**values):
    return ProjectConfig({"updateLine": {"lines": LINES, **values}, "language": "vi", "fontSizes": {"cardValue": 24}})


class MeasureTest(unittest.TestCase):
    def test_text_ignores_filters_and_reads_number_keys(self):
        measures = plan_measures(LINES, MODEL, config())["measures"]
        self.assertEqual([m["name"] for m in measures], ["All"])
        dax = measures[0]["expression"]
        self.assertIn("MAX('A'[Day]), REMOVEFILTERS()", dax)
        self.assertIn("DATE(INT(k / 10000)", dax)
        self.assertIn("Dữ liệu mới nhất: ", dax)
        self.assertEqual(dax.count("("), dax.count(")") + dax.count('" (') - dax.count(')"'))

    def test_wrong_settings(self):
        for line in ({"measure": "KPI.X", "dates": ["A[Nope]"]}, {"measure": "KPI.X", "dates": ["Day"]}, {"measure": "KPI.X"}):
            with self.assertRaises(ConfigError):
                plan_measures([line], MODEL, config())


class PlaceTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def add(self, name, kind, field, x=24, y=104, width=500, height=100):
        path = self.dir / "visuals" / name / "visual.json"
        path.parent.mkdir(parents=True)
        path.write_text(json.dumps({"name": name, "position": {"x": x, "y": y, "z": 1, "width": width, "height": height},
                                    "visual": {"visualType": kind, "query": {"queryState": {"Values": {
                                        "projections": [{"queryRef": field}]}}}}}), encoding="utf-8")

    def place(self, page="Trang A", **values):
        return place_line(self.dir, {"displayName": page, "width": 1920, "height": 1080}, config(**values))

    def test_right_and_left_corner(self):
        self.add("f", "slicer", "A.x", y=12, height=72)
        self.add("c", "lineChart", "A.x", y=116)
        for corner, x in (("right", 1920 - 24 - 320), ("left", 24)):
            item, reason = self.place(corner=corner)
            self.assertEqual((item.position["x"], item.position["y"], reason), (x, 90, ""))
            self.assertEqual(item.fields, ["KPI.All"])
        self.assertEqual(self.place("Trang B")[0].fields, ["KPI.Old"])

    def test_running_twice_changes_nothing_and_fonts_stay(self):
        self.add("c", "lineChart", "A.x")
        item, _ = self.place()
        item.path.parent.mkdir(parents=True)
        item.path.write_text(json.dumps(item.data), encoding="utf-8")
        again, _ = self.place()
        self.assertEqual(again.data, again.original)
        page = {"displayName": "Trang A", "width": 1920, "height": 1080}
        items, _ = sync_page(self.dir, page, config(), False, 4)
        self.assertEqual([i.data for i in items if i.path == item.path], [item.data])

    def test_skipped(self):
        self.assertIsNone(self.place()[0])  # nothing on the page
        self.add("s", "slicer", "A.x", x=24, y=0, height=80)
        self.assertIsNone(self.place()[0])  # only a filter
        self.add("c", "lineChart", "A.x")
        item, reason = self.place(y=50)
        self.assertIsNone(item)
        self.assertIn("slicer", reason)


class CheckTest(unittest.TestCase):
    def test_every_page_with_data_needs_the_line(self):
        chart = Visual("lineChart", 0, 100, 100, 100, "Chỉ số A theo nhóm")
        line = Visual("cardVisual", 0, 78, 100, 20, None, fields=["KPI.All"])
        low = Visual("cardVisual", 0, 300, 100, 20, None, fields=["KPI.All"])

        def found(*visuals, settings=config()):
            pages, findings = split_update_lines([Page("P", 1920, 900, list(visuals))], settings)
            return pages[0].visuals, [level for level, _, _ in findings]

        self.assertEqual(found(chart, line), ([chart], []))
        self.assertEqual(found(chart), ([chart], ["LỖI"]))
        self.assertEqual(found(chart, low), ([chart], ["LỖI"]))
        self.assertEqual(found(chart, settings=ProjectConfig()), ([chart], ["NHẮC"]))
        self.assertEqual(found(), ([], []))


if __name__ == "__main__":
    unittest.main()
