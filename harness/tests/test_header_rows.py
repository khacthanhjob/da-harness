import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_report_design import Page, Visual, check_headers, check_page  # noqa: E402
from header_rows import build_header, filter_kind  # noqa: E402
from project_config import ProjectConfig  # noqa: E402
from report_fonts import literal_value  # noqa: E402
from sync_layout import Item  # noqa: E402


def objects(group, **values):
    return {group: [{"properties": {k: {"expr": {"Literal": {"Value": v}}} for k, v in values.items()}}]}


class HeaderRowsTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.dir = Path(folder.name)
        self.items = []
        self.groups = None

    def add(self, name, kind, x, width, y=12, height=72, field="A.x", order=None):
        position = {"x": x, "y": y, "width": width, "height": height}
        if order is not None:
            position["tabOrder"] = order
        path = self.dir / f"{name}.json"
        path.write_text(json.dumps({"position": position, "visual": {
            "visualType": kind, "query": {"queryState": {"Values": {"projections": [{"queryRef": field}]}}}}}))
        self.items.append(Item(path))
        return self.items[-1]

    def build(self, tabs=1, width=1920, **settings):
        self.page = {"displayName": "Trang A", "width": width, "height": 1000}
        config = ProjectConfig({"dateColumn": "'Date'[Date]", **settings})
        created, problem, missing = build_header(self.dir, self.page, self.items, config, tabs,
                                                 new_filters=self.groups)
        self.items += created
        return problem, missing

    def xs(self, *items):
        return [i.position["x"] for i in items]

    def of(self, kind):
        return next(i for i in self.items if i.type == kind)

    def test_kinds(self):
        self.assertEqual(filter_kind("slicer", objects("data", mode="'Dropdown'"), "A.x"), "dropdown")
        self.assertEqual(filter_kind("slicer", objects("data", startDate="datetime'2026-01-01T00:00:00'"), "A.x"), "date")
        self.assertEqual(filter_kind("slicer", objects("data", mode="'Relative'"), "A.x"), "date")
        self.assertEqual(filter_kind("slicer", objects("data", mode="'Dropdown'"), "Date.Month", "Date"), "date")
        self.assertEqual(filter_kind("slicer", objects("data", startDate="5D"), "A.x"), "dropdown")
        self.assertEqual(filter_kind("slicer", objects("general", orientation="1D"), "A.x"), "button")
        self.assertEqual(filter_kind("advancedSlicerVisual", {}, "A.x"), "button")

    def test_two_rows_and_stable(self):
        logo = self.add("logo", "image", 24, 126, y=24, height=49)
        date = self.add("d", "slicer", 174, 270, field="Date.Date")
        drop = self.add("s", "slicer", 460, 168)
        button = self.add("b", "advancedSlicerVisual", 660, 500)
        line = self.add("line", "cardVisual", 24, 500, y=90, height=20, field="KPI.Updated")
        chart = self.add("chart", "lineChart", 24, 800, y=116)
        for _ in range(2):  # the second run changes nothing
            self.assertEqual(self.build(tabs=3, header={"updateMeasures": ["KPI.Updated"], "logoOffset": {"x": -4, "y": -1.5}}), ("", []))
            title, navigation = self.of("textbox"), self.of("pageNavigator")
            self.assertEqual(self.xs(logo, title, navigation), [20, 166, 1476])
            self.assertEqual(logo.position["y"], 12)
            self.assertEqual(title.position["width"], 1476 - 16 - 166)
            self.assertEqual((title.position["y"], title.position["height"]), (17, 47))
            self.assertEqual(self.xs(button, drop, date), [24, 556, 1626])
            self.assertEqual({i.position["y"] for i in (button, drop, date)}, {76})
            self.assertEqual((chart.position["y"], line.position["y"]), (200, 174))
            self.assertEqual(len(self.items), 8)
        self.assertEqual(self.page["height"], 1000)
        self.assertEqual([i.position["tabOrder"] for i in (logo, title, navigation, button, drop, date)], [0, 1, 2, 3, 4, 5])

    def test_sets_of_buttons(self):
        first = self.add("a", "advancedSlicerVisual", 24, 168, field="A.Kind")
        second = self.add("b", "advancedSlicerVisual", 208, 504, field="A.y")
        second.data["visual"]["visualContainerObjects"] = {"title": objects("title", show="false", text="'Nhóm'")["title"]}
        drop = self.add("s", "slicer", 728, 168)
        self.build()
        self.assertEqual(self.xs(first, second, drop), [24, 224, 760])
        self.assertEqual([i.position["height"] for i in (first, second, drop)], [92, 92, 64])
        titles = [i.data["visual"]["visualContainerObjects"]["title"][0]["properties"] for i in (first, second)]
        self.assertEqual([t["text"]["expr"]["Literal"]["Value"] for t in titles], ["'Kind'", "'Nhóm'"])
        self.assertEqual([t["show"]["expr"]["Literal"]["Value"] for t in titles], ["true", "true"])

    def test_filters_line_up_by_their_boxes(self):
        drops = [self.add(name, "slicer", x, 168) for name, x in (("a", 24), ("b", 208))]
        date = self.add("d", "slicer", 500, 270, field="Date.Date")
        for item, mode in zip((*drops, date), ("'Dropdown'", "'Dropdown'", "'Between'")):
            item.data["visual"]["objects"] = objects("data", mode=mode)
            item.data["visual"]["visualContainerObjects"] = {"title": objects("title", show="true", text="'Nhóm'")["title"]}
        for _ in range(2):
            self.build()
            # The boxes are at 24-180, 196-352 and ..-1896.
            self.assertEqual(self.xs(*drops, date), [18, 190, 1642])
        visual = date.data["visual"]
        header = visual["objects"]["header"][0]["properties"]
        self.assertEqual([header[k]["expr"]["Literal"]["Value"] for k in ("text", "show")], ["'Nhóm'", "true"])
        self.assertEqual(visual["visualContainerObjects"]["title"][0]["properties"]["show"]["expr"]["Literal"]["Value"], "false")

    def test_check_sets_of_buttons(self):
        def codes(title, x, found=None, **header):
            sets = [Visual("advancedSlicerVisual", left, 0, 168, 84, title, filter_kind="button", filter_objects=found or {})
                    for left in (24, x)]
            page = Page("P", 1920, 900, [*sets, Visual("cardVisual", 0, 116, 100, 50, None)])
            return [code for _, code, _ in check_page(page, ProjectConfig({"header": header}))]
        self.assertEqual(codes("Nhóm", 224), [])
        self.assertEqual(codes("Nhóm", 208), ["L11"])
        self.assertEqual(codes(None, 224), ["L11"])
        self.assertEqual(codes("Nhóm", 224, selectAllButton="All"), ["L15"])
        select_all = objects("selection", selectAllCheckboxEnabled="true")
        self.assertEqual(codes("Nhóm", 224, {**select_all, **objects("data", isInvertedSelectionMode="true")}, selectAllButton="All"), [])
        self.assertEqual(codes("Nhóm", 224, {**select_all, **objects("general", filter="x")}, selectAllButton="All"), [])
        extra = {"value": [{"properties": {}, "selector": {"id": "series:selectall"}}]}
        self.assertEqual(codes("Nhóm", 224, extra), ["L15"])

    def test_buttons_look_selected_when_nothing_is_filtered(self):
        def value(item, name, prop):
            return literal_value(item.data["visual"]["objects"][name][0]["properties"][prop])
        free = self.add("a", "advancedSlicerVisual", 24, 504, field="A.a")
        chosen = self.add("b", "advancedSlicerVisual", 600, 168, field="A.b")
        forced = self.add("c", "advancedSlicerVisual", 900, 168, field="A.c")
        layout = objects("layout", rowCount="1L", columnCount="4L", maxTiles="4L", cellPadding="8L")
        free.data["visual"]["objects"] = {**layout, **objects("selection", singleSelect="true")}
        chosen.data["visual"]["objects"] = objects("general", filter="'x'")
        forced.data["visual"]["objects"] = objects("selection", strictSingleSelect="true")
        start = [copy.deepcopy(i.data["visual"]["objects"]) for i in self.items]
        for _ in range(2):  # the second run changes nothing
            self.build(header={"selectAllButton": "All"})
            self.assertEqual([i.position["width"] for i in (free, chosen, forced)], [632, 168, 168])
            self.assertEqual((value(free, "layout", "columnCount"), value(free, "layout", "maxTiles")), (5, 5))
            self.assertIs(value(free, "data", "isInvertedSelectionMode"), True)
            self.assertIs(value(free, "selection", "singleSelect"), True)
            self.assertEqual([len(free.data["visual"]["objects"]["value"]), value(free, "value", "text")], [1, "All"])
        self.assertNotIn("data", chosen.data["visual"]["objects"])
        self.assertNotIn("value", forced.data["visual"]["objects"])
        self.build()  # without the setting everything goes back
        self.assertEqual([i.position["width"] for i in (free, chosen, forced)], [504, 168, 168])
        self.assertEqual([i.data["visual"]["objects"] for i in (free, chosen, forced)], start)

    def test_empty_page_and_single_page(self):
        self.assertEqual(self.build(), ("", []))
        self.assertEqual([i.type for i in self.items], ["textbox"])
        self.assertEqual(self.page["height"], 1000)

    def test_content_under_the_header_moves_down(self):
        title = self.add("title", "textbox", 30, 200, y=0, height=40)
        chart = self.add("chart", "lineChart", 100, 500, y=30, height=300)
        self.build()
        self.assertEqual((title.position["x"], chart.position["y"], self.page["height"]), (24, 96, 1066))
        self.assertEqual(len(self.items), 2)

    def test_wanted_filters(self):
        wanted = {"filters": [{"field": "A.y", "label": "Nhóm"}]}
        self.assertEqual(self.build(header=wanted), ("", ["Nhóm"]))
        self.assertNotIn("slicer", {i.type for i in self.items})
        self.groups = {"A.y": {"groupName": "g"}}
        self.assertEqual(self.build(header=wanted), ("", []))
        self.assertEqual(self.of("slicer").data["visual"]["syncGroup"], {"groupName": "g"})
        self.assertEqual(self.xs(self.of("slicer")), [18])

    def test_too_many_filters(self):
        self.add("d", "slicer", 174, 270, field="Date.Date")
        self.add("w", "advancedSlicerVisual", 460, 1600)
        self.assertIn("không đủ chỗ", self.build()[0])
        self.assertTrue(all(i.data == i.original for i in self.items))

    def test_header_check(self):
        def codes(*boxes):
            visuals = [Visual(kind, x, y, width, 50, None) for kind, x, y, width in boxes]
            visuals.append(Visual("cardVisual", 24, 200, 100, 50, None))
            page = Page("P", 1920, 900, visuals)
            return [message.partition(":")[0] for _, _, message in check_headers([page, Page("Q", 1920, 900)], ProjectConfig())]
        title, navigation = ("textbox", 200, 17, 900), ("pageNavigator", 1196, 12, 700)
        self.assertEqual(codes(title, navigation, ("slicer", 24, 76, 168)), [])
        self.assertEqual(codes(title, navigation, ("slicer", 24, 12, 168)), ["bộ lọc phải nằm ở hàng thứ hai"])
        self.assertEqual(codes(("image", 24, 30, 126), title, navigation), ["logo, tên trang và thanh chọn trang không thẳng hàng"])
        self.assertEqual(len(codes(("slicer", 24, 12, 168))), 2)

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

        def alignment(y, title):
            row = [Visual("slicer", x, top, 168, 64, title, filter_kind="dropdown") for x, top in ((24, 76), (208, y))]
            return [code for _, code, _ in check_page(Page("P", 1920, 900, [*row, Visual("cardVisual", 24, 200, 100, 50, None)]))]
        self.assertEqual(alignment(76, None), [])
        self.assertEqual(alignment(80, None), ["L13"])
        self.assertEqual(alignment(76, "Nhóm"), ["L13"])


if __name__ == "__main__":
    unittest.main()
