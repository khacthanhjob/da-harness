import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, check_page, load_pbir  # noqa: E402


def chart(title="Chỉ số A theo nhóm", x=0, y=0, **kwargs):
    return Visual("lineChart", x, y, 100, 100, title, **kwargs)


def codes(*visuals):
    return [code for _, code, _ in check_page(Page("P", 1600, 900, list(visuals)))]


class CheckPageTest(unittest.TestCase):
    def test_clean_page(self):
        self.assertEqual(codes(chart(), chart("Chỉ số A theo tháng", x=200)), [])

    def test_titles(self):
        self.assertEqual(codes(chart(None)), ["T1"])
        self.assertEqual(codes(chart("")), ["T1"])
        self.assertEqual(codes(chart(title_shown=False)), ["T1"])
        self.assertEqual(codes(chart("Nhóm")), ["T2"])
        self.assertEqual(codes(chart(), chart(x=200)), ["T3"])
        self.assertEqual(codes(chart("Chỉ số theo theo nhóm")), ["T4"])

    def test_cards_need_no_title(self):
        self.assertEqual(codes(Visual("cardVisual", 0, 0, 10, 10, None)), [])

    def test_layout(self):
        other = "Chỉ số A theo tháng"
        self.assertEqual(codes(chart(x=1550)), ["L1"])
        self.assertEqual(codes(chart(), chart(other, x=50)), ["L2"])
        self.assertEqual(codes(chart(), chart(other, x=200, y=3)), ["L3"])
        many = [chart(f"Chỉ số A theo nhóm {i}", x=i * 150) for i in range(9)]
        self.assertEqual(codes(*many), ["L4"])

    def test_alt_text(self):
        self.assertEqual(codes(chart(has_alt_text=False)), ["A1"])

    def test_hidden_visuals_are_ignored(self):
        self.assertEqual(codes(chart(), chart(None, hidden=True)), [])


class LoadPbirTest(unittest.TestCase):
    def test_reads_pages_and_titles(self):
        with tempfile.TemporaryDirectory() as tmp:
            definition = Path(tmp) / "definition"
            visual_dir = definition / "pages" / "p1" / "visuals" / "v1"
            visual_dir.mkdir(parents=True)
            (definition / "report.json").write_text(json.dumps({"themeCollection": {"customTheme": {"name": "T"}}}))
            (definition / "pages" / "p1" / "page.json").write_text(
                json.dumps({"displayName": "Tổng quan", "width": 1600, "height": 900}))
            (visual_dir / "visual.json").write_text(json.dumps({
                "position": {"x": 1, "y": 2, "width": 3, "height": 4},
                "visual": {"visualType": "lineChart", "visualContainerObjects": {
                    "title": [{"properties": {"text": {"expr": {"Literal": {"Value": "'Chỉ số A'"}}}}}]}},
            }))
            theme, pages = load_pbir(Path(tmp))
        self.assertEqual(theme, "T")
        self.assertEqual(pages[0].visuals, [Visual("lineChart", 1, 2, 3, 4, "Chỉ số A", has_alt_text=False)])


if __name__ == "__main__":
    unittest.main()
