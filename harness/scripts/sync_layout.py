"""Give every page the same header, font sizes, inner spacing and visual sizes (.pbip report in PBIR format).

Header: logo | page title over the "data updated" line | filters, at one place on every page.
Existing titles, update cards and filters are moved and kept (with their selections).
A missing title or update line is created; missing filters only with --add-filters,
because a filter synced with other pages changes the numbers on this one. Fonts follow `fontSizes`. Edges that are almost aligned are
snapped together, so neighbouring charts get equal sizes. Empty space inside charts, tables and cards is reduced to
`chartSpace` and `compactCards`, which leaves more room for the data.

Usage: python harness/scripts/sync_layout.py <Name.Report> [--apply] [--no-header] [--add-filters]
       [--page <page>] [--snap <px>]
Without --apply it only lists the changes. If the report is open in Power BI Desktop, the changes show up there
(setting `autoReload`), unless Desktop has unsaved work.
Settings in harness.json: header, fontSizes, fontFamily, titleFontFamily, chartSpace, compactCards.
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
from typing import Any, Dict, Iterator, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_card import CARD_SPACE, VISUAL_SCHEMA, literal  # noqa: E402
from desktop_bridge import apply_changes  # noqa: E402
from project_config import DEFAULTS, ConfigError, ProjectConfig, load_config  # noqa: E402

FILTER_TYPES = {"slicer", "advancedSlicerVisual"}
# Decoration may lie under the header; everything else would be covered by it.
BACKGROUND_TYPES = {"image", "shape", "basicShape", "textbox", "actionButton"}
MIN_PAGE_WIDTH = 800  # narrower pages are tooltips
TITLE_HEIGHT_SHARE = 0.68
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
    """No title and no background, so the header reads as one strip."""
    return {
        "title": [{"properties": {"show": literal(False)}}],
        "background": [{"properties": {"show": literal(False)}}],
        "general": [{"properties": {"altText": literal(alt_text)}}],
    }


def title_visual(text: str) -> Dict[str, Any]:
    run = {"value": text, "textStyle": {"fontWeight": "bold"}}
    return {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [run]}]}}]},
        "visualContainerObjects": bare(text),
    }


def update_visual(measure: str) -> Dict[str, Any]:
    return {
        "visualType": "card",
        "query": {"queryState": {"Values": {"projections": [field_of(measure, "Measure")]}}},
        "objects": {"categoryLabels": [{"properties": {"show": literal(False)}}]},
        "visualContainerObjects": bare(measure.partition(".")[2]),
    }


def filter_visual(field: str, label: str, sync_group: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "visualType": "slicer",
        "query": {"queryState": {"Values": {"projections": [field_of(field, "Column")]}}},
        "objects": {
            "data": [{"properties": {"mode": literal("Dropdown")}}],
            "header": [{"properties": {"show": literal(True), "text": literal(label)}}],
        },
        "visualContainerObjects": bare(label),
        # The same choice applies on every page.
        "syncGroup": sync_group,
    }


def logo_visual(resource: str) -> Dict[str, Any]:
    url = {"expr": {"ResourcePackageItem": {
        "PackageName": "RegisteredResources", "PackageType": 1, "ItemName": resource}}}
    return {
        "visualType": "image",
        "objects": {"general": [{"properties": {"imageUrl": url}}]},
        "visualContainerObjects": bare("Logo"),
    }


def set_text_style(visual: Dict[str, Any], size: float, family: Optional[str]) -> None:
    for item in visual.get("objects", {}).get("general", []):
        for paragraph in item.get("properties", {}).get("paragraphs", []):
            for run in paragraph.get("textRuns", []):
                style = run.setdefault("textStyle", {})
                style["fontSize"] = f"{size:g}pt"
                if family:
                    style["fontFamily"] = family


def set_update_style(visual: Dict[str, Any], size: float, family: Optional[str]) -> None:
    names = {"card": ["labels"], "multiRowCard": ["dataLabels", "cardTitle"], "cardVisual": ["value"]}
    for name in names.get(visual["visualType"], []):
        by_default_id = visual["visualType"] == "cardVisual"
        set_property(visual.setdefault("objects", {}), name, "fontSize", size, by_default_id)
        if family:
            set_property(visual["objects"], name, "fontFamily", family, by_default_id)


def header_width(page: Dict[str, Any], header: Dict[str, Any]) -> float:
    return header["width"] or page["width"] - 2 * header["x"]


def build_header(
    page_dir: Path, page: Dict[str, Any], items: List[Item], header: Dict[str, Any],
    sizes: Dict[str, Any], family: Optional[str], logo_resource: Optional[str],
    new_filters: Optional[Dict[str, Dict[str, Any]]], title_family: Optional[str] = None,
) -> Tuple[List[Item], str, List[str]]:
    """Place the header parts.

    `new_filters` maps each filter field to the sync group of a new filter; None = create none.
    Returns the parts (nothing if the page is skipped), the reason for skipping, and the missing filters.
    """
    x, y, height = header["x"], header["y"], header["height"]
    width = header_width(page, header)
    bottom = y + height
    parts: List[Item] = []

    def adopt(found: Iterator[Item], role: str, visual: Dict[str, Any]) -> Item:
        item = next((i for i in found if i not in parts), None)
        if item is None:
            z = max((int(i.position.get("z", 0)) for i in items), default=0) + len(parts) + 1
            item = new_item(page_dir, role, visual, z)
        parts.append(item)
        return item

    free = sorted((i for i in items if i.free), key=lambda i: (i.position["y"], i.position["x"]))

    if logo_resource:
        name = new_item(page_dir, "logo", {}, 0).data["name"]
        logo = adopt((i for i in free if i.data["name"] == name), "logo", logo_visual(logo_resource))
        logo.place(**{k: header["logo"][k] for k in ("x", "y", "width", "height")})

    gap, filter_width = header["filterGap"], header["filterWidth"]
    filters = header["filters"]
    filters_width = len(filters) * (filter_width + gap)
    title_height = round(height * TITLE_HEIGHT_SHARE)
    title = adopt(
        (i for i in free if i.type == "textbox" and i.position["y"] < bottom), "title", title_visual(page["displayName"]))
    title.place(x, y, width - filters_width, title_height)
    set_text_style(title.data["visual"], sizes["pageTitle"], title_family or family)

    measures = header["updateMeasures"]
    if measures:
        update = adopt(
            (i for i in free if i.type in ("card", "multiRowCard", "cardVisual") and set(i.fields) & set(measures)
             and len(i.fields) == 1),
            "update", update_visual(measures[0]))
        update.place(x, y + title_height, width - filters_width, height - title_height)
        set_update_style(update.data["visual"], sizes["updateText"], family)

    left = x + width - filters_width + gap
    missing = []
    for index, entry in enumerate(filters):
        found = [i for i in free if i.type in FILTER_TYPES and i.fields == [entry["field"]]]
        if not found and new_filters is None:
            missing.append(entry["label"])
            continue
        group = (new_filters or {}).get(entry["field"], {})
        item = adopt(iter(found), entry["field"], filter_visual(entry["field"], entry["label"], group))
        item.place(left + index * (filter_width + gap), y, filter_width, height)
        if item.type == "slicer":
            set_property(item.data["visual"].setdefault("objects", {}), "header", "text", entry["label"])

    blocked = [
        i for i in free
        if i not in parts and i.type not in BACKGROUND_TYPES
        and i.position["y"] < bottom - 1 and i.position["y"] + i.position["height"] > y + 1
        and i.position["x"] + i.position["width"] > x + 1 and i.position["x"] < x + width - 1
    ]
    if blocked:
        return [], f"{len(blocked)} visual đang nằm trong vùng thanh tiêu đề (y {y:g}–{bottom:g})", []
    return parts, "", missing


# --- Sizes -----------------------------------------------------------------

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
    page_dir: Path, page: Dict[str, Any], config: ProjectConfig, with_header: bool, snap: float,
    logo_resource: Optional[str] = None, new_filters: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[List[Item], List[str]]:
    """All visuals of a page after syncing, and notes for the user."""
    sizes = {**DEFAULTS["fontSizes"], **config["fontSizes"]}
    space = {**DEFAULTS["chartSpace"], **config["chartSpace"]}
    header = {**DEFAULTS["header"], **config["header"]}
    items = [Item(path) for path in sorted(page_dir.glob("visuals/*/visual.json"))]
    notes: List[str] = []
    parts: List[Item] = []
    if with_header and page["width"] >= MIN_PAGE_WIDTH and page.get("visibility") != "HiddenInViewMode":
        before = {id(item): copy.deepcopy(item.data) for item in items}
        parts, reason, missing = build_header(
            page_dir, page, items, header, sizes, config["fontFamily"], logo_resource, new_filters,
            config["titleFontFamily"])
        if reason:
            for item in items:
                item.data = before[id(item)]
            notes.append(f"bỏ qua thanh tiêu đề: {reason}")
        if missing:
            notes.append(f"trang không có bộ lọc: {', '.join(missing)} (thêm bằng --add-filters nếu cần)")
        items += [part for part in parts if part.original is None]
    update_lines = [i for i in items if len(i.fields) == 1 and i.fields[0] in config.update_measures()]
    for item in items:
        if "visual" in item.data and item not in update_lines:
            sync_fonts(item.data["visual"], sizes, config["fontFamily"], config["titleFontFamily"])
            sync_space(item.data["visual"], space, config["compactCards"] and item not in parts)
    movable = [i for i in items if i.free and i not in parts and i not in update_lines and i.type not in BACKGROUND_TYPES]
    right_edge = header["x"] + header_width(page, header)
    if movable and not snap_sizes(movable, snap, header["x"], right_edge):
        notes.append("giữ nguyên kích thước: nắn thẳng sẽ làm visual đè lên nhau")
    return items, notes


def sync_groups(report: Path, filters: List[Dict[str, str]]) -> Dict[str, Dict[str, Any]]:
    """The sync group for a new filter on each field: the one other pages use, if any."""
    groups = {f["field"]: {"groupName": f["field"], "fieldChanges": True, "filterChanges": True} for f in filters}
    for path in sorted((report / "definition" / "pages").glob("*/visuals/*/visual.json")):
        item = Item(path)
        group = item.data.get("visual", {}).get("syncGroup")
        if group and item.free and item.fields[:1] and item.fields[0] in groups:
            groups[item.fields[0]] = group
    return groups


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
    parser.add_argument("--no-header", action="store_true", help="Only sync fonts and sizes.")
    parser.add_argument("--add-filters", action="store_true", help="Create header filters a page does not have.")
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
        header = {**DEFAULTS["header"], **config["header"]}
        logo = header["logo"]
        new_filters = sync_groups(args.report, header["filters"]) if args.add_filters else None
        resource = None
        if logo and not args.no_header:
            resource = register_image(args.report, config.root / logo["path"], args.apply)
        total = 0
        for page_dir, page in pages:
            items, notes = sync_page(page_dir, page, config, not args.no_header, args.snap, resource, new_filters)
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
