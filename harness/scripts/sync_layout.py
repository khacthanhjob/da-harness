"""Give every page the same font sizes, inner spacing and visual sizes (.pbip report in PBIR format).

Fonts follow `fontSizes`. Edges that are almost aligned are snapped together, so neighbouring charts get equal sizes.
Empty space inside charts, tables and cards is reduced to `chartSpace` and `compactCards`, which leaves more room for
the data. Subtitles of charts are turned off (`chartSubtitles`). All corners get the radius of
`cornerRadius`. The page header is placed by header_rows.py.

Usage: python harness/scripts/sync_layout.py <Name.Report> [--apply] [--page <page>] [--snap <px>]
Without --apply it only lists the changes. If the report is open in Power BI Desktop, the changes show up there
(setting `autoReload`), unless Desktop has unsaved work.
Settings in harness.json: fontSizes, fontFamily, titleFontFamily, chartSpace, chartSubtitles, compactCards, cornerRadius.
"""
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import shutil
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_card import CARD_SPACE, VISUAL_SCHEMA, literal  # noqa: E402
from desktop_bridge import apply_changes  # noqa: E402
from project_config import DEFAULTS, ConfigError, ProjectConfig, load_config  # noqa: E402

FILTER_TYPES = {"slicer", "advancedSlicerVisual"}
# Decoration may lie under the header; everything else would be covered by it.
BACKGROUND_TYPES = {"image", "shape", "basicShape", "textbox", "actionButton"}
NAVIGATION_TYPES = {"pageNavigator", "bookmarkNavigator"}
MIN_PAGE_WIDTH = 800  # narrower pages are tooltips
# Text that names something uses the title font; numbers and everything else the content font.
TITLE_ROLES = {"pageTitle", "chartTitle", "cardLabel", "filterLabel"}

AXIS_CHARTS = {
    "lineChart", "areaChart", "stackedAreaChart", "hundredPercentStackedAreaChart", "barChart", "clusteredBarChart",
    "hundredPercentStackedBarChart", "columnChart", "clusteredColumnChart", "hundredPercentStackedColumnChart",
    "lineClusteredColumnComboChart", "lineStackedColumnComboChart", "ribbonChart", "waterfallChart",
}
# The axis on the right has its own font settings, kept in a different place by each kind of chart.
COMBO_CHARTS = {t for t in AXIS_CHARTS if t.endswith("ComboChart")}
RIGHT_AXIS_CHARTS = {"lineChart", "areaChart", "stackedAreaChart"}
DEFAULT_RADIUS = 10  # for a theme that does not say
RADIUS_SHARES = {"control": 0.6, "input": 0.4}
PLAIN_CARDS = {"card", "multiRowCard", "kpi"}
SHARE_CHARTS = {"pieChart", "donutChart", "funnel"}
TABLES = {"tableEx", "pivotTable"}
BAR_CHARTS = {t for t in AXIS_CHARTS if "bar" in t.lower() or "column" in t.lower()}


def font_parts(visual_type: str) -> List[Tuple[str, str, str, str]]:
    """(role, object, size property, font property) of the text inside a visual."""
    if visual_type == "slicer":
        return [("filterLabel", "header", "textSize", "fontFamily"), ("filterValue", "items", "textSize", "fontFamily")]
    if visual_type == "advancedSlicerVisual":
        return [("filterValue", "value", "fontSize", "fontFamily")]
    if visual_type == "cardVisual":
        return [
            ("cardValue", "value", "fontSize", "fontFamily"),
            ("cardLabel", "label", "fontSize", "fontFamily"),
            ("cardText", "referenceLabelTitle", "titleFontSize", "titleFontFamily"),
            ("cardText", "referenceLabelValue", "valueFontSize", "valueFontFamily"),
            ("cardText", "referenceLabelDetail", "detailFontSize", "detailFontFamily"),
        ]
    if visual_type in AXIS_CHARTS:
        names = ["categoryAxis", "valueAxis", "legend", "labels"]
    elif visual_type == "scatterChart":
        names = ["categoryAxis", "valueAxis", "legend", "categoryLabels"]
    elif visual_type in SHARE_CHARTS:
        names = ["legend", "labels"]
    elif visual_type == "treemap":
        names = ["legend", "labels", "categoryLabels"]
    elif visual_type in {"shapeMap", "filledMap", "map"}:
        names = ["legend"]
    elif visual_type in TABLES:
        names = ["columnHeaders", "values", "total"] + (["rowHeaders", "subTotals"] if visual_type == "pivotTable" else [])
        return [("tableText", name, "fontSize", "fontFamily") for name in names]
    else:
        return []
    parts = [("chartText", name, "fontSize", "fontFamily") for name in names]
    if visual_type in COMBO_CHARTS:
        parts.append(("chartText", "valueAxis", "secFontSize", "secFontFamily"))
    elif visual_type in RIGHT_AXIS_CHARTS:
        parts.append(("chartText", "y2Axis", "secFontSize", "secFontFamily"))
    return parts


def has_chart_title(visual_type: str) -> bool:
    return bool(font_parts(visual_type)) and visual_type not in FILTER_TYPES | {"cardVisual"}


def number(value: Any) -> Optional[float]:
    """The number in a literal such as {"expr": {"Literal": {"Value": "12D"}}}."""
    try:
        return float(value["expr"]["Literal"]["Value"].rstrip("DL"))
    except (KeyError, TypeError, ValueError, AttributeError):
        return None


def text_parts(visual_type: str) -> List[Tuple[str, str, str, str, str]]:
    """(role, "objects" or "visualContainerObjects", object, size property, font property) of all text of a visual."""
    parts = [(role, "objects", *rest) for role, *rest in font_parts(visual_type)]
    if has_chart_title(visual_type):
        parts += [("chartTitle", "visualContainerObjects", "title", "fontSize", "fontFamily"),
                  ("chartSubtitle", "visualContainerObjects", "subTitle", "fontSize", "fontFamily")]
    return parts


def set_property(objects: Dict[str, Any], name: str, prop: str, value: Any, default_id: bool = False) -> None:
    """Set a property for the whole visual, and wherever a part of it has its own value."""
    items = objects.setdefault(name, [])

    def is_base(item: Dict[str, Any]) -> bool:
        return item.get("selector") == {"id": "default"} if default_id else not item.get("selector")

    base = next((item for item in items if is_base(item)), None)
    if base is None:
        base = {"properties": {}, **({"selector": {"id": "default"}} if default_id else {})}
        items.append(base)
    base.setdefault("properties", {})[prop] = literal(value)
    for item in items:
        if prop in item.get("properties", {}):
            item["properties"][prop] = literal(value)


def sync_space(visual: Dict[str, Any], space: Dict[str, Optional[float]], compact_cards: bool) -> None:
    """Reduce the empty space inside a visual."""
    kind = visual["visualType"]
    if kind == "cardVisual" and compact_cards:
        for name, values in CARD_SPACE.items():
            if name == "referenceLabelLayout" and "referenceLabel" not in visual.get("objects", {}):
                continue
            for prop, value in values.items():
                set_property(visual.setdefault("objects", {}), name, prop, value, default_id=True)
    if not has_chart_title(kind):
        return
    containers = visual.setdefault("visualContainerObjects", {})
    gap, plot = space["titleGap"], space["plotGap"]
    settings = [
        ("padding", "top", space["top"]), ("padding", "bottom", space["bottom"]),
        ("padding", "left", space["side"]), ("padding", "right", space["side"]),
        ("spacing", "spaceBelowTitle", gap), ("spacing", "spaceBelowSubTitle", gap),
        ("spacing", "spaceAboveDivider", gap), ("spacing", "spaceAbovePlotArea", plot),
        # Without this, Power BI ignores the other gaps.
        ("spacing", "customizeSpacing", None if gap is None and plot is None else True),
    ]
    for name, prop, value in settings:
        if value is not None:
            set_property(containers, name, prop, value)
    if kind in BAR_CHARTS and space["barGap"] is not None:
        set_property(visual.setdefault("objects", {}), "categoryAxis", "innerPadding", space["barGap"])


def corner_radius(config: ProjectConfig, theme_radius: Any = None) -> Dict[str, Optional[float]]:
    """`cornerRadius` in px. Small objects get less, or they would look rounder than the large ones."""
    radius = {**DEFAULTS["cornerRadius"], **config["cornerRadius"]}
    from_theme = theme_radius if isinstance(theme_radius, (int, float)) else DEFAULT_RADIUS
    if radius["panel"] == "theme":
        radius["panel"] = from_theme
    base = from_theme if radius["panel"] is None else radius["panel"]
    for kind, share in RADIUS_SHARES.items():
        if radius[kind] == "auto":
            radius[kind] = int(base * share + 0.5)
    return radius


def corner_parts(
    visual_type: str, radius: Dict[str, Optional[float]], shape: Any = None,
) -> List[Tuple[str, str, str, Any, bool]]:
    """(where, object, property, value, selector "default") that give a visual the right corners.

    `shape` is the shape a button has now: one that is no rectangle was chosen on purpose and stays.
    """
    panel, control = radius["panel"], radius["control"]
    if has_chart_title(visual_type) or visual_type in PLAIN_CARDS:
        parts = [("visualContainerObjects", "border", "radius", panel, False)]
    elif visual_type in {"cardVisual", "advancedSlicerVisual"}:
        # In px: "rectangleRounded" counts in % of the size, so that a taller card would get rounder corners.
        parts = [
            ("objects", "shapeCustomRectangle", "rectangleRoundedCurve",
             panel if visual_type == "cardVisual" else control, True),
            ("objects", "shapeCustomRectangle", "tileShape", "rectangleRoundedByPixel", True),
            ("objects", "shapeCustomRectangle", "rectangleRoundedCurveCustomStyle", False, True),
        ]
    elif visual_type in NAVIGATION_TYPES | {"actionButton"}:
        if shape and not str(shape).startswith("rectangle"):
            return []
        parts = [("objects", "shape", "rectangleRoundedCurve", control, True),
                 ("objects", "shape", "tileShape", "rectangleRoundedByPixel", True)]
    elif visual_type == "slicer":
        parts = [("objects", "dropdown", "borderRadius", radius["input"], False)]
    else:
        return []
    return parts if parts[0][3] is not None else []


def sync_corners(visual: Dict[str, Any], radius: Dict[str, Optional[float]]) -> None:
    shapes = [i["properties"]["tileShape"] for i in visual.get("objects", {}).get("shape", [])
              if "tileShape" in i.get("properties", {})]
    shape = shapes[0]["expr"]["Literal"]["Value"].strip("'") if shapes else None
    for where, name, prop, value, by_default_id in corner_parts(visual["visualType"], radius, shape):
        set_property(visual.setdefault(where, {}), name, prop, value, by_default_id)


def sync_fonts(
    visual: Dict[str, Any], sizes: Dict[str, Optional[float]], family: Optional[str], title_family: Optional[str] = None
) -> None:
    kind = visual["visualType"]
    for role, where, name, size_prop, family_prop in text_parts(kind):
        by_default_id = kind in ("cardVisual", "advancedSlicerVisual") and where == "objects"
        font = (title_family or family) if role in TITLE_ROLES else family
        if sizes.get(role) is not None:
            set_property(visual.setdefault(where, {}), name, size_prop, sizes[role], by_default_id)
        if font:
            set_property(visual.setdefault(where, {}), name, family_prop, font, by_default_id)


# --- Pages -----------------------------------------------------------------

class Item:
    """A visual.json file."""

    def __init__(self, path: Path, data: Optional[Dict[str, Any]] = None) -> None:
        self.path = path
        self.original = json.loads(path.read_text(encoding="utf-8-sig")) if data is None else None
        self.data = copy.deepcopy(self.original) if data is None else data

    @property
    def type(self) -> str:
        return self.data.get("visual", {}).get("visualType", "group")

    @property
    def position(self) -> Dict[str, Any]:
        return self.data["position"]

    @property
    def free(self) -> bool:
        """Visible and placed on the page itself, not inside a group."""
        return "visual" in self.data and "parentGroupName" not in self.data and not self.data.get("isHidden")

    @property
    def fields(self) -> List[str]:
        states = self.data.get("visual", {}).get("query", {}).get("queryState", {})
        return [p.get("queryRef", "") for state in states.values() for p in state.get("projections", [])]

    def place(self, x: float, y: float, width: float, height: float) -> None:
        self.position.update(x=x, y=y, width=width, height=height)


def field_of(name: str, kind: str) -> Dict[str, Any]:
    """'Table.Field' as a query projection."""
    table, _, prop = name.partition(".")
    return {
        "field": {kind: {"Expression": {"SourceRef": {"Entity": table}}, "Property": prop}},
        "queryRef": name, "nativeQueryRef": prop, "active": True,
    }


def new_item(page_dir: Path, role: str, visual: Dict[str, Any], z: int) -> Item:
    name = "header" + hashlib.sha256(f"{page_dir.name}\n{role}".encode("utf-8")).hexdigest()[:14]
    return Item(page_dir / "visuals" / name / "visual.json", {
        "$schema": VISUAL_SCHEMA, "name": name,
        "position": {"x": 0, "y": 0, "z": z, "width": 0, "height": 0}, "visual": visual,
    })


def bare(alt_text: str) -> Dict[str, Any]:
    """No title and no background, so the header reads as one area."""
    return {
        "title": [{"properties": {"show": literal(False)}}],
        "background": [{"properties": {"show": literal(False)}}],
        "general": [{"properties": {"altText": literal(alt_text)}}],
    }


def logo_visual(resource: str) -> Dict[str, Any]:
    url = {"expr": {"ResourcePackageItem": {
        "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": resource}}}
    return {
        "visualType": "image",
        "objects": {"general": [{"properties": {"imageUrl": url}}]},
        "visualContainerObjects": bare("Logo"),
    }


def snap_values(values: List[float], tolerance: float, anchor: Optional[float] = None) -> Dict[float, float]:
    """Map values at most `tolerance` apart to one value: the anchor, else a round one, else the most common."""
    counts = Counter(values)
    if anchor is not None:
        counts[anchor] += 0
    result: Dict[float, float] = {}
    cluster: List[float] = []
    for value in sorted(counts) + [float("inf")]:
        if cluster and value - cluster[0] > tolerance:
            best = max(cluster, key=lambda v: (v == anchor, v % 10 == 0, counts[v], -v))
            if best != anchor and abs(best - round(best, -1)) <= 1:
                best = round(best, -1)
            result.update({v: best for v in cluster})
            cluster = []
        cluster.append(value)
    return result


def overlapping(boxes: List[Tuple[float, float, float, float]]) -> set:
    return {
        (a, b) for a in range(len(boxes)) for b in range(a + 1, len(boxes))
        if min(boxes[a][2], boxes[b][2]) - max(boxes[a][0], boxes[b][0]) > 1
        and min(boxes[a][3], boxes[b][3]) - max(boxes[a][1], boxes[b][1]) > 1
    }


def snap_sizes(items: List[Item], tolerance: float, left_edge: float, right_edge: float) -> bool:
    """Align edges that nearly match each other or the header. Returns False, changing nothing, if visuals would then overlap."""
    boxes = []
    for item in items:
        p = item.position
        left, top = round(p["x"]), round(p["y"])
        boxes.append((left, top, round(p["x"] + p["width"]), round(p["y"] + p["height"])))
    anchors = (left_edge, None, right_edge, None)
    maps = [snap_values([box[side] for box in boxes], tolerance, anchors[side]) for side in range(4)]
    snapped = [tuple(maps[side][box[side]] for side in range(4)) for box in boxes]
    if overlapping(snapped) - overlapping(boxes):
        return False
    for item, (left, top, right, bottom) in zip(items, snapped):
        item.place(left, top, right - left, bottom - top)
    return True


# --- Report ----------------------------------------------------------------

def register_image(report: Path, image: Path, apply: bool) -> str:
    """Add an image to the report's resources and return its resource name."""
    digest = hashlib.sha256(image.read_bytes()).hexdigest()[:16]
    name = f"logo{digest}{image.suffix.lower()}"
    path = report / "definition" / "report.json"
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    packages = data.setdefault("resourcePackages", [])
    package = next((p for p in packages if p.get("name") == "RegisteredResources"), None)
    if package is None:
        package = {"name": "RegisteredResources", "type": "RegisteredResources", "items": []}
        packages.append(package)
    if apply and all(i.get("name") != name for i in package["items"]):
        package["items"].append({"name": name, "path": name, "type": "Image"})
        target = report / "StaticResources" / "RegisteredResources" / name
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(image, target)
        path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return name


def sync_page(
    page_dir: Path, page: Dict[str, Any], config: ProjectConfig, snap: float, theme_radius: Any = None,
) -> Tuple[List[Item], List[str]]:
    """All visuals of a page after syncing, and notes for the user."""
    sizes = {**DEFAULTS["fontSizes"], **config["fontSizes"]}
    space = {**DEFAULTS["chartSpace"], **config["chartSpace"]}
    radius = corner_radius(config, theme_radius)
    margin = {**DEFAULTS["header"], **config["header"]}["x"]
    items = [Item(path) for path in sorted(page_dir.glob("visuals/*/visual.json"))]
    notes: List[str] = []
    update_lines = [i for i in items if len(i.fields) == 1 and i.fields[0] in config.update_measures()]
    for item in items:
        if "visual" in item.data and item not in update_lines:
            sync_fonts(item.data["visual"], sizes, config["fontFamily"], config["titleFontFamily"])
            sync_space(item.data["visual"], space, config["compactCards"])
            sync_corners(item.data["visual"], radius)
            if not config["chartSubtitles"] and has_chart_title(item.type):
                # Set it even when nothing is there: some themes turn the subtitle on by default.
                set_property(item.data["visual"].setdefault("visualContainerObjects", {}), "subTitle", "show", False)
    controls = FILTER_TYPES | NAVIGATION_TYPES | BACKGROUND_TYPES
    top = min((i.position["y"] for i in items if i.free and i not in update_lines and i.type not in controls), default=0)
    # header_rows.py places what stands above the content.
    movable = [i for i in items if i.free and i not in update_lines and i.type not in BACKGROUND_TYPES
               and (i.type not in controls or i.position["y"] >= top)]
    if movable and not snap_sizes(movable, snap, margin, page["width"] - margin):
        notes.append("giữ nguyên kích thước: nắn thẳng sẽ làm visual đè lên nhau")
    return items, notes


def describe(item: Item) -> str:
    name = ", ".join(item.fields[:1]) or item.type
    if item.original is None:
        return f"thêm     {item.type} {name}"
    keys = ("x", "y", "width", "height")
    old, new = ([round(p[k], 1) for k in keys] for p in (item.original["position"], item.position))
    if old != new:
        return f"đổi chỗ  {item.type} {name}: {old} -> {new}"
    return f"định dạng {item.type} {name}"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--apply", action="store_true", help="Write the changes.")
    parser.add_argument("--page", help="Only this page.")
    parser.add_argument("--snap", type=float, default=4, help="Align edges up to this many px apart (default: 4).")
    args = parser.parse_args()
    try:
        config = load_config()
        files = sorted((args.report / "definition" / "pages").glob("*/page.json"))
        pages = [(path.parent, json.loads(path.read_text(encoding="utf-8-sig"))) for path in files]
        if args.page:
            pages = [(d, p) for d, p in pages if p["displayName"].casefold() == args.page.casefold()]
        if not pages:
            raise ValueError("không tìm thấy trang nào; cần thư mục .Report định dạng PBIR và đúng tên trang")
        total = 0
        from report_fonts import panel_radius, report_themes  # that module needs this one

        theme_radius = panel_radius(report_themes(args.report))
        for page_dir, page in pages:
            items, notes = sync_page(page_dir, page, config, args.snap, theme_radius)
            changed = [item for item in items if item.data != item.original]
            total += len(changed)
            print(f"\n[{page['displayName']}] {len(changed)} visual thay đổi")
            for note in notes:
                print(f"  NHẮC {note}")
            only_format = sum(describe(item).startswith("định dạng") for item in changed)
            if only_format:
                print(f"  định dạng {only_format} visual chỉ đổi chữ hoặc khoảng trắng bên trong")
            for item in changed:
                text = describe(item)
                if not text.startswith("định dạng"):
                    print(f"  {text}")
                if args.apply:
                    item.path.parent.mkdir(parents=True, exist_ok=True)
                    item.path.write_text(json.dumps(item.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ConfigError, ValueError, KeyError) as error:
        print(f"Không đồng bộ được {args.report}: {error}", file=sys.stderr)
        return 1
    print(f"\n{'Đã ghi' if args.apply else 'Mới xem trước, chưa ghi:'} {total} visual."
          + ("" if args.apply else " Thêm --apply để ghi."))
    if args.apply and total and config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
