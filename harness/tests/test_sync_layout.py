import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, check_consistency, check_page, load_pbir  # noqa: E402
from project_config import DEFAULTS, ProjectConfig  # noqa: E402
from report_fonts import Text  # noqa: E402
from sync_layout import corner_radius, literal, register_image, snap_values, sync_corners, sync_fonts, sync_page, sync_space  # noqa: E402

CONFIG = ProjectConfig({"fontFamily": "Arial"})


def visual(kind, x, y, width, height, field="", **extra):
    query = {"query": {"queryState": {"Values": {"projections": [{"queryRef": field}]}}}} if field else {}
    return {
        "name": f"{kind}{x}{y}", "position": {"x": x, "y": y, "z": 0, "width": width, "height": height},
        "visual": {"visualType": kind, **query, **extra},
    }


def size(value):
    return {"fontSize": {"expr": {"Literal": {"Value": value}}}}


class SyncTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.report = Path(folder.name)

    def page(self, name, *visuals):
        page_dir = self.report / "definition" / "pages" / name
        page = {"displayName": name, "width": 1600, "height": 900}
        page_dir.mkdir(parents=True)
        (page_dir / "page.json").write_text(json.dumps(page), encoding="utf-8")
        for number, data in enumerate(visuals):
            path = page_dir / "visuals" / str(number) / "visual.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps(data), encoding="utf-8")
        return page_dir, page

    def sync(self, page):
        items, notes = sync_page(*page, CONFIG, 4)
        for item in items:
            item.path.parent.mkdir(parents=True, exist_ok=True)
            item.path.write_text(json.dumps(item.data), encoding="utf-8")
        return items, notes

    def test_fonts_replace_every_override(self):
        labels = [{"properties": size("9D"), "selector": {"metadata": "x"}}]
        items, _ = self.sync(self.page("A", visual("lineChart", 100, 100, 500, 300, objects={"labels": labels})))
        data = next(i for i in items if i.type == "lineChart").data["visual"]
        for item in data["objects"]["labels"]:
            self.assertEqual(item["properties"]["fontSize"], size("11D")["fontSize"])
        self.assertEqual(data["objects"]["y2Axis"][0]["properties"]["secFontSize"], size("11D")["fontSize"])
        title = data["visualContainerObjects"]["title"][0]["properties"]
        self.assertEqual(title["fontSize"], size("12D")["fontSize"])

    def test_no_subtitles(self):
        shown = [{"properties": {"show": literal(True)}}]
        page = self.page("A", visual("lineChart", 100, 100, 500, 300, visualContainerObjects={"subTitle": shown}))
        items, _ = self.sync(page)
        self.assertEqual(items[0].data["visual"]["visualContainerObjects"]["subTitle"][0]["properties"]["show"], literal(False))
        chart = Visual("lineChart", 0, 0, 10, 10, "Chỉ số A theo nhóm", texts=[Text("chartSubtitle", 11, None)])
        self.assertEqual([code for _, code, _ in check_page(Page("P", 1920, 900, [chart]))], ["T5"])

    def test_corners(self):
        radius = corner_radius(ProjectConfig(), 10)
        kinds = ("lineChart", "cardVisual", "advancedSlicerVisual", "pageNavigator", "slicer")
        data = {kind: {"visualType": kind} for kind in kinds}
        for item in data.values():
            sync_corners(item, radius)
        self.assertEqual(data["lineChart"]["visualContainerObjects"]["border"][0]["properties"], {"radius": literal(10)})
        for kind, value in (("cardVisual", 10), ("advancedSlicerVisual", 6)):
            tile = data[kind]["objects"]["shapeCustomRectangle"][0]
            self.assertEqual(tile["properties"]["rectangleRoundedCurve"], literal(value))
            self.assertEqual(tile["properties"]["tileShape"], literal("rectangleRoundedByPixel"))
            self.assertEqual(tile["selector"], {"id": "default"})
        self.assertEqual(data["slicer"]["objects"]["dropdown"][0]["properties"], {"borderRadius": literal(4)})

        pill = {"visualType": "actionButton", "objects": {"shape": [{"properties": {"tileShape": literal("pill")}}]}}
        image, off = {"visualType": "image"}, {"visualType": "lineChart"}
        before = json.dumps([pill, image, off])
        for item in (pill, image):
            sync_corners(item, radius)
        sync_corners(off, {"panel": None, "control": None, "input": None})
        self.assertEqual(json.dumps([pill, image, off]), before)

    def test_corners_follow_the_theme(self):
        def values(theme=None, **settings):
            return tuple(corner_radius(ProjectConfig({"cornerRadius": settings}), theme)[k] for k in ("panel", "control", "input"))
        self.assertEqual(values(10), (10, 6, 4))
        self.assertEqual(values(5), (5, 3, 2))
        self.assertEqual(values(0), (0, 0, 0))
        self.assertEqual(values(), (10, 6, 4))
        self.assertEqual(values(10, panel=20, input=3), (20, 12, 3))
        self.assertEqual(values(10, panel=None), (None, 6, 4))

    def test_checker_reports_corners(self):
        page = self.page("A", visual("cardVisual", 24, 100, 300, 100, "T.M", objects={"shapeCustomRectangle": [
            {"properties": {"tileShape": literal("rectangleRounded"), "rectangleRoundedCurve": literal(10)},
             "selector": {"id": "default"}}]}))
        (self.report / "definition/report.json").write_text("{}")

        def codes():
            return [code for _, code, _ in check_page(load_pbir(self.report)[1][0]) if code == "L12"]
        self.assertEqual(codes(), ["L12"])
        self.sync(page)
        self.assertEqual(codes(), [])

    def test_titles_and_content_have_their_own_font(self):
        data = {"visualType": "cardVisual"}
        sync_fonts(data, DEFAULTS["fontSizes"], "Arial", "Georgia")
        fonts = {name: next(v for k, v in items[0]["properties"].items() if k.lower().endswith("fontfamily"))
                 for name, items in data["objects"].items()}
        self.assertEqual(fonts["label"], literal("Georgia"))
        self.assertEqual(fonts["value"], literal("Arial"))
        self.assertNotIn("fontSize", data["objects"]["value"][0]["properties"])

    def test_inner_space(self):
        def chart(kind):
            return {"visualType": kind, "objects": {}}

        space = DEFAULTS["chartSpace"]
        bars, line, table, card, image = (chart(k) for k in ("columnChart", "lineChart", "tableEx", "cardVisual", "image"))
        for visual in (bars, line, table, card, image):
            sync_space(visual, space, True)
        self.assertEqual(bars["visualContainerObjects"]["padding"][0]["properties"]["left"], literal(space["side"]))
        self.assertEqual(bars["objects"]["categoryAxis"][0]["properties"]["innerPadding"], literal(space["barGap"]))
        self.assertNotIn("categoryAxis", line["objects"])
        self.assertIn("spacing", table["visualContainerObjects"])
        self.assertIn("padding", card["objects"])
        self.assertNotIn("referenceLabelLayout", card["objects"])
        self.assertEqual(image, chart("image"))

        untouched = [chart("columnChart"), chart("cardVisual")]
        for visual in untouched:
            sync_space(visual, dict.fromkeys(space), False)
        self.assertEqual([v["objects"] for v in untouched], [{}, {}])
        self.assertEqual(untouched[0]["visualContainerObjects"], {})

    def test_nearly_equal_charts_become_equal(self):
        items, _ = self.sync(self.page(
            "A", visual("barChart", 100.4, 101, 300, 199), visual("lineChart", 420, 100, 302, 200.3)))
        boxes = [i.position for i in items if i.type.endswith("Chart")]
        self.assertEqual([(b["y"], b["height"]) for b in boxes], [(100, 200), (100, 200)])

    def test_snap_prefers_anchor_then_round_values(self):
        self.assertEqual(snap_values([1577, 1576], 4, 1580), {1577: 1580, 1576: 1580, 1580: 1580})
        self.assertEqual(snap_values([559, 560, 559], 4), {559: 560, 560: 560})
        self.assertEqual(snap_values([24, 40], 4), {24: 24, 40: 40})

    def test_checker_reports_differences_between_pages(self):
        self.page("A", visual("slicer", 0, 100, 200, 80, "Date.Year"))
        self.page("B", visual("slicer", 0, 100, 200, 90, "Date.Year"))
        (self.report / "definition/report.json").write_text("{}")
        self.assertEqual([code for _, code, _ in check_consistency(load_pbir(self.report)[1])], ["F2"])

    def test_logo_is_registered_once(self):
        image = self.report / "logo.png"
        image.write_bytes(b"png")
        (self.report / "definition").mkdir()
        report_file = self.report / "definition/report.json"
        report_file.write_text("{}")
        names = {register_image(self.report, image, apply) for apply in (False, True, True)}
        self.assertEqual(len(names), 1)
        self.assertEqual(len(json.loads(report_file.read_text())["resourcePackages"][0]["items"]), 1)
        self.assertTrue((self.report / "StaticResources/RegisteredResources" / names.pop()).is_file())


if __name__ == "__main__":
    unittest.main()
