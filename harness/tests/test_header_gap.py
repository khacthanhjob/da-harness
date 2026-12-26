import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, check_page  # noqa: E402
from header_gap import spread  # noqa: E402
from sync_layout import Item  # noqa: E402


class SpreadTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)

    def item(self, name, kind, y, height, field="A.x", **extra):
        path = self.dir / f"{name}.json"
        path.write_text(json.dumps({"position": {"x": 0, "y": y, "width": 10, "height": height}, **extra, "visual": {
            "visualType": kind, "query": {"queryState": {"Values": {"projections": [{"queryRef": field}]}}}}}))
        return Item(path)

    def test_content_moves_as_one_and_only_once(self):
        items = [self.item("f", "slicer", 12, 72), self.item("line", "cardVisual", 78, 20, "KPI.Updated"),
                 self.item("card", "cardVisual", 104, 100), self.item("late filter", "slicer", 220, 50),
                 self.item("chart", "lineChart", 280, 100), self.item("child", "lineChart", 300, 5, parentGroupName="g")]
        page = {"height": 400}
        self.assertEqual(spread(page, items, 32, {"KPI.Updated"}), 12)
        self.assertEqual([i.position["y"] for i in items], [12, 78, 116, 232, 292, 300])
        self.assertEqual(page["height"], 412)
        self.assertEqual(spread(page, items, 32, {"KPI.Updated"}), 0)

    def test_page_without_header(self):
        self.assertEqual(spread({"height": 400}, [self.item("chart", "lineChart", 0, 100)], 32, set()), 0)

    def test_check(self):
        def codes(y):
            visuals = [Visual("slicer", 0, 0, 100, 84, None), Visual("cardVisual", 0, y, 100, 50, None)]
            return [code for _, code, _ in check_page(Page("P", 1920, 900, visuals))]
        self.assertEqual(codes(100), ["L8"])
        self.assertEqual(codes(116), [])


if __name__ == "__main__":
    unittest.main()
