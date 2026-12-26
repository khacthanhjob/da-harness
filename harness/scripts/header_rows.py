"""Give every page the same header in two rows (rules L9, L10).

  Row 1: logo | page title                                  page navigation
  Row 2: button filters, dropdown filters                      date filters

Every set of buttons shows its name above it and stands apart from the next set (rule L11). Labels and boxes of all
filters line up, without the empty space Power BI leaves around them (rule L13). A click on a button filters by
that button (rule L15).

Existing parts are moved and kept, with their selections. A missing title is created; a missing logo or page navigation
is copied from another page (navigation only when the report has several pages). Everything below moves by the same
distance, and the page height with it. A page whose filters do not fit in one row is left as it is.

Usage: python harness/scripts/header_rows.py <Name.Report> [--apply] [--page <page>] [--add-filters]
Without --apply it only lists the changes. Settings in harness.json: header, headerGap, visualGap, titleFontFamily,
fontSizes.pageTitle and dateColumn (every filter on a column of that table counts as a date filter).
"""
from __future__ import annotations

import argparse
import copy
import json
import sys
from pathlib import Path
from typing import Any, Collection, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_bridge import apply_changes  # noqa: E402
from project_config import DEFAULTS, ConfigError, ProjectConfig, load_config  # noqa: E402
from report_fonts import literal_value  # noqa: E402
from sync_layout import (  # noqa: E402
    BACKGROUND_TYPES, FILTER_TYPES, MIN_PAGE_WIDTH, NAVIGATION_TYPES, Item, bare, describe, field_of, literal,
    logo_visual, new_item, register_image, set_property,
)

# Space between the name of a set of buttons and the buttons: they start at the same height as the box of a dropdown.
LABEL_GAP = 7
SELECT_ALL = {"id": "series:selectall"}  # the "select all" button of a set
KINDS = ["button", "dropdown", "date"]  # left to right
Template = Tuple[Dict[str, Any], float, float]  # visual, width, height


# --- Filters ---------------------------------------------------------------

def date_table(config: ProjectConfig) -> str:
    return (config["dateColumn"] or "").partition("[")[0].strip().strip("'").replace("''", "'")


def filter_kind(visual_type: str, objects: Dict[str, Any], field: str, dates: str = "") -> str:
    """One of KINDS. `dates` is the date table, "" when it is not known."""
    def value(group: str, name: str) -> str:
        for entry in objects.get(group, []):
            found = entry.get("properties", {}).get(name, {})
            if isinstance(found, dict) and "expr" in found:
                return str(found["expr"].get("Literal", {}).get("Value", ""))
        return ""

    if (dates and field.partition(".")[0].casefold() == dates.casefold()
            or value("data", "mode") == "'Relative'"
            or any(value("data", edge).startswith("datetime'") for edge in ("startDate", "endDate"))):
        return "date"
    if visual_type != "slicer" or value("general", "orientation") in ("1D", "1L"):
        return "button"
    return "dropdown"


def rows_of(items: List[Any], top: Any, height: Any) -> List[List[Any]]:
    """Items whose heights overlap by more than half stand in one row."""
    rows: List[List[Any]] = []
    for item in sorted(items, key=top):
        first = rows[-1][0] if rows else None
        if first is not None and top(first) + height(first) - top(item) > min(height(first), height(item)) / 2:
            rows[-1].append(item)
        else:
            rows.append([item])
    return rows


def filter_inset(visual_type: str, objects: Dict[str, Any], insets: Dict[str, List[float]]) -> Tuple[float, float]:
    """Empty space left and right of the box a reader sees."""
    mode = next((e["properties"]["mode"]["expr"]["Literal"]["Value"] for e in objects.get("data", [])
                 if "expr" in e.get("properties", {}).get("mode", {})), "")
    if visual_type != "slicer" or mode not in {"'Dropdown'", "'Between'"}:
        return 0, 0
    left, right = insets["dropdown" if mode == "'Dropdown'" else "date"]
    return left, right


def filter_places(
    filters: List[Item], left: float, right: float, gap: float, dates: str, insets: Dict[str, List[float]],
) -> Optional[List[Tuple[Item, float]]]:
    """(filter, x) in reading order, keeping the order inside each kind; None when they do not fit.

    Each set of buttons is a group of its own: buttons of two sets would look like one set otherwise.
    """
    groups: Dict[str, List[Item]] = {kind: [] for kind in KINDS}
    for item in filters:
        kind = filter_kind(item.type, item.data["visual"].get("objects", {}), next(iter(item.fields), ""), dates)
        groups[kind].append(item)

    inset = {id(i): filter_inset(i.type, i.data["visual"].get("objects", {}), insets) for i in filters}

    def width(item: Item) -> float:
        return item.position["width"] - sum(inset[id(item)])

    def size(group: List[Item]) -> float:
        return sum(map(width, group)) + gap * (len(group) - 1)

    sets = [("button", [item]) for item in groups["button"]]
    used = [(kind, group) for kind, group in sets + [(kind, groups[kind]) for kind in KINDS[1:]] if group]
    between = 2 * gap  # groups stand further apart than the filters inside one
    if len(used) > 1:
        between = min(between, (right - left - sum(size(group) for _, group in used)) / (len(used) - 1))
    if used and (between < gap or size(used[0][1]) > right - left):
        return None
    places, x = [], left
    for kind, group in used:
        if kind == "date":
            x = right - size(group)
        for item in group:
            places.append((item, round(x - inset[id(item)][0], 2)))
            x += width(item) + gap
        x += between - gap
    return places


def text_drop(row: float, size: Optional[float]) -> int:
    """How far to lower the title: a text box writes from its top, after 5 px of padding, not in the middle."""
    return max(0, round(row / 2 - 5 - 0.5 * size * 4 / 3)) if size else 0


def label_buttons(item: Item, size: Optional[float], family: Optional[str]) -> None:
    """Show the name of a set of buttons above it, in the style of the other filter labels."""
    containers = item.data["visual"].setdefault("visualContainerObjects", {})
    title: Dict[str, Any] = {}
    for entry in containers.get("title", []):
        title.update(entry.get("properties", {}))
    if "text" not in title:
        set_property(containers, "title", "text", next(iter(item.fields), "").partition(".")[2])
    for name, value in (("show", True), ("bold", True), ("fontSize", size), ("fontFamily", family)):
        if value:
            set_property(containers, "title", name, value)
    set_property(containers, "spacing", "customizeSpacing", True)
    set_property(containers, "spacing", "spaceAbovePlotArea", LABEL_GAP)


def button_setting(objects: Dict[str, Any], name: str, prop: str) -> Any:
    values = [literal_value(entry["properties"][prop]) for entry in objects.get(name, [])
              if prop in entry.get("properties", {}) and not entry.get("selector")]
    return values[-1] if values else None


def shows_all(objects: Dict[str, Any]) -> bool:
    """Whether a set of buttons looks selected as a whole while it filters nothing (rule L15)."""
    if button_setting(objects, "selection", "strictSingleSelect") is True:  # one button is always on
        return True
    filtered = any("filter" in entry.get("properties", {}) for entry in objects.get("general", []))
    return (button_setting(objects, "selection", "selectAllCheckboxEnabled") is True
            and (filtered or button_setting(objects, "data", "isInvertedSelectionMode") is True))


def resize_buttons(item: Item, change: int) -> None:
    """Make room for `change` more buttons of the same size, in a set with one row."""
    objects = item.data["visual"]["objects"]
    count, rows, space = (button_setting(objects, "layout", name) for name in ("columnCount", "rowCount", "cellPadding"))
    if rows != 1 or not isinstance(count, (int, float)) or count < 1 or count + change < 1:
        return
    space = space if isinstance(space, (int, float)) else 8
    item.position["width"] = round((item.position["width"] + space) * (count + change) / count - space)
    base = next(entry for entry in objects["layout"] if not entry.get("selector"))["properties"]
    for name in ("columnCount", "maxTiles"):
        base[name] = {"expr": {"Literal": {"Value": f"{int(count) + change}L"}}}


def show_all_buttons(item: Item, text: str) -> None:
    """Show every button as selected while nothing is filtered, and add the "select all" button, called `text`.

    In that state a click takes the clicked button out. "Select all" switches all buttons off and on, so that a reader
    can also go to a single one. A saved selection stays.
    """
    objects = item.data["visual"].setdefault("objects", {})
    if button_setting(objects, "selection", "strictSingleSelect") is True:
        return
    entries = objects.setdefault("value", [])
    if not any(entry.get("selector") == SELECT_ALL and "text" in entry["properties"] for entry in entries):
        # Power BI's own text, "Deselect all", does not fit on a small button.
        entries.append({"properties": {"text": literal(text)}, "selector": dict(SELECT_ALL)})
    if button_setting(objects, "selection", "selectAllCheckboxEnabled") is not True:
        set_property(objects, "selection", "selectAllCheckboxEnabled", True)
        resize_buttons(item, 1)
    if not any("filter" in entry.get("properties", {}) for entry in objects.get("general", [])):
        set_property(objects, "data", "isInvertedSelectionMode", True)


def one_click_buttons(item: Item) -> None:
    """Undo `show_all_buttons`: a click filters by the clicked button. Other sets of buttons stay as they are."""
    objects = item.data["visual"].get("objects", {})
    if not any(entry.get("selector") == SELECT_ALL for entry in objects.get("value", [])):
        return
    if button_setting(objects, "selection", "selectAllCheckboxEnabled") is True:
        resize_buttons(item, -1)
    objects["value"] = [entry for entry in objects["value"] if entry.get("selector") != SELECT_ALL]
    for name, prop in (("selection", "selectAllCheckboxEnabled"), ("data", "isInvertedSelectionMode")):
        for entry in objects.get(name, []):
            entry.get("properties", {}).pop(prop, None)
        objects[name] = [entry for entry in objects.get(name, []) if entry.get("properties")]
    for name in ("value", "selection", "data"):
        if not objects[name]:
            del objects[name]


def label_slicer(item: Item, size: Optional[float], family: Optional[str]) -> None:
    """Show the name in the slicer's own header: it lines up with the box, the title of the visual does not."""
    visual = item.data["visual"]
    containers, objects = visual.setdefault("visualContainerObjects", {}), visual.setdefault("objects", {})
    title: Dict[str, Any] = {}
    for entry in containers.get("title", []):
        title.update(entry.get("properties", {}))
    if title.get("show") == literal(True) and "text" in title:
        for entry in objects.setdefault("header", [{"properties": {}}]):
            entry.setdefault("properties", {})["text"] = copy.deepcopy(title["text"])
    set_property(containers, "title", "show", False)
    # Without `responsive` off, a low date filter shrinks its text and then turns into an icon.
    set_property(objects, "general", "responsive", False)
    for name, value in (("show", True), ("bold", True), ("textSize", size), ("fontFamily", family)):
        if value:
            set_property(objects, "header", name, value)


# --- Header ----------------------------------------------------------------

def title_visual(text: str) -> Dict[str, Any]:
    run = {"value": text, "textStyle": {"fontWeight": "bold"}}
    return {
        "visualType": "textbox",
        "objects": {"general": [{"properties": {"paragraphs": [{"textRuns": [run]}]}}]},
        "visualContainerObjects": bare(text),
    }


def set_text_style(visual: Dict[str, Any], size: float, family: Optional[str]) -> None:
    for item in visual.get("objects", {}).get("general", []):
        for paragraph in item.get("properties", {}).get("paragraphs", []):
            for run in paragraph.get("textRuns", []):
                style = run.setdefault("textStyle", {})
                style["fontSize"] = f"{size:g}pt"
                if family:
                    style["fontFamily"] = family


def navigator_visual() -> Dict[str, Any]:
    return {
        "visualType": "pageNavigator",
        "objects": {"pages": [{"properties": {"showHiddenPages": literal(False)}}]},
        "visualContainerObjects": {"general": [{"properties": {"altText": literal("Page navigation")}}]},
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


def find_parts(items: List[Item], page_width: float, update_measures: Collection[str]) -> Dict[str, Any]:
    """The header parts a page has now, its "data updated" lines, and the top of its content (None = no content)."""
    free = sorted((i for i in items if i.free), key=lambda i: (i.position["x"], i.position["y"]))
    lines = [i for i in free if len(i.fields) == 1 and i.fields[0] in update_measures]
    top = min((i.position["y"] for i in free
               if i not in lines and i.type not in FILTER_TYPES | NAVIGATION_TYPES | BACKGROUND_TYPES), default=None)
    limit = float("inf") if top is None else top

    def above(types: Collection[str]) -> List[Item]:
        return [i for i in free if i.type in types and i.position["y"] < limit
                and i.position["y"] + i.position["height"] / 2 < limit]

    return {
        "top": top,
        "lines": [i for i in lines if i.position["y"] < limit],
        # A wide image is a page background.
        "logo": next((i for i in above({"image"}) if i.position["width"] < page_width / 3), None),
        "title": next(iter(sorted(above({"textbox"}), key=lambda i: i.position["y"])), None),
        "navigation": next(iter(above({"pageNavigator"})), None),
        "filters": [i for i in above(FILTER_TYPES) if i.position["y"] + i.position["height"] <= limit + 1],
    }


def build_header(
    page_dir: Path, page: Dict[str, Any], items: List[Item], config: ProjectConfig, tabs: int = 1,
    logo: Optional[Template] = None, navigation: Optional[Dict[str, Any]] = None,
    new_filters: Optional[Dict[str, Dict[str, Any]]] = None,
) -> Tuple[List[Item], str, List[str]]:
    """Place the header and move the content below it.

    `tabs` is the number of pages in the navigation. `new_filters` maps each filter field to the sync group of a new
    filter; None = create none. Returns the new parts, the reason for skipping the page, and the missing filters.
    """
    header = {**DEFAULTS["header"], **config["header"]}
    gap, margin, y = config["visualGap"], header["x"], header["y"]
    right = page["width"] - margin
    found = find_parts(items, page["width"], config.update_measures())
    created: List[Item] = []

    def add(role: str, visual: Dict[str, Any], width: float = 0, height: float = 0) -> Item:
        z = max((int(i.position.get("z", 0)) for i in items), default=0) + len(created) + 1
        item = new_item(page_dir, role, visual, z)
        item.place(right, y, width, height)
        created.append(item)
        return item

    filters, missing = list(found["filters"]), []
    for entry in header["filters"]:
        item = next((i for i in items if i.free and i.type in FILTER_TYPES and i.fields == [entry["field"]]), None)
        if item is None and new_filters is None:
            missing.append(entry["label"])
            continue
        if item is None:
            visual = filter_visual(entry["field"], entry["label"], (new_filters or {}).get(entry["field"], {}))
            item = add(entry["field"], visual, header["filterWidth"])
        elif item.type == "slicer":
            set_property(item.data["visual"].setdefault("objects", {}), "header", "text", entry["label"])
        if item not in filters:
            filters.append(item)
    before = [(item, copy.deepcopy(item.data)) for item in filters]
    for item in filters:
        if item.type == "advancedSlicerVisual":
            if header["selectAllButton"]:
                show_all_buttons(item, header["selectAllButton"])
            else:
                one_click_buttons(item)
    places = filter_places(filters, margin, right, gap, date_table(config),
                           {**DEFAULTS["header"]["filterInset"], **header["filterInset"]})
    if places is None:
        for item, data in before:
            item.data = data
        return [], "hàng bộ lọc không đủ chỗ; hãy bớt hoặc thu hẹp bộ lọc", missing

    order: List[Item] = []
    logo_item = found["logo"] or (add("logo", *copy.deepcopy(logo)) if logo else None)
    row = max(header["height"], logo_item.position["height"] if logo_item else 0)
    title_left, title_right = margin, right
    if logo_item:
        p = logo_item.position
        offset = {**DEFAULTS["header"]["logoOffset"], **header["logoOffset"]}
        logo_item.place(margin + offset["x"], y + (row - p["height"]) / 2 + offset["y"], p["width"], p["height"])
        title_left += p["width"] + gap
        order.append(logo_item)
    title = found["title"] or add("title", title_visual(page["displayName"]))
    order.append(title)
    if found["navigation"] or tabs > 1:
        item = found["navigation"] or add("navigation", copy.deepcopy(navigation) or navigator_visual())
        width = tabs * header["navigationTabWidth"]
        item.place(right - width, y, width, row)
        title_right -= width + gap
        order.append(item)
    if title_right - title_left < 100:
        return [], "hàng đầu không đủ chỗ cho tên trang; giảm header.navigationTabWidth", missing
    size = {**DEFAULTS["fontSizes"], **config["fontSizes"]}["pageTitle"]
    drop = text_drop(row, size)
    title.place(title_left, y + drop, title_right - title_left, row - drop)
    if size:
        set_text_style(title.data["visual"], size, config["titleFontFamily"] or config["fontFamily"])

    bottom = y + row
    if places:
        sizes = {**DEFAULTS["fontSizes"], **config["fontSizes"]}
        for item, x in places:
            buttons = item.type == "advancedSlicerVisual"
            label = {"advancedSlicerVisual": label_buttons, "slicer": label_slicer}.get(item.type)
            if label:
                label(item, sizes["filterLabel"], config["titleFontFamily"] or config["fontFamily"])
            item.place(x, bottom + header["rowGap"], item.position["width"],
                       header["buttonHeight" if buttons else "filterHeight"])
            order.append(item)
        bottom += header["rowGap"] + max(item.position["height"] for item, _ in places)
    for number, item in enumerate(order):  # the Tab key follows the reading order
        item.position["tabOrder"] = number

    if found["top"] is not None:
        shift = bottom + config["headerGap"] - found["top"]
        if abs(shift) >= 1:
            for item in items:
                if ("parentGroupName" not in item.data and item not in order and item not in found["lines"]
                        and item.position["y"] >= found["top"] - 1):
                    item.position["y"] += shift
            page["height"] += shift
    for item in found["lines"]:
        item.position["y"] = bottom + (config["headerGap"] - item.position["height"]) / 2
    return created, "", missing


# --- Report ----------------------------------------------------------------

def sync_groups(report: Path, filters: List[Dict[str, str]]) -> Dict[str, Dict[str, Any]]:
    """The sync group for a new filter on each field: the one other pages use, if any."""
    groups = {f["field"]: {"groupName": f["field"], "fieldChanges": True, "filterChanges": True} for f in filters}
    for path in sorted((report / "definition" / "pages").glob("*/visuals/*/visual.json")):
        item = Item(path)
        group = item.data.get("visual", {}).get("syncGroup")
        if group and item.free and item.fields[:1] and item.fields[0] in groups:
            groups[item.fields[0]] = group
    return groups


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--apply", action="store_true", help="Write the changes.")
    parser.add_argument("--page", help="Only this page.")
    parser.add_argument("--add-filters", action="store_true", help="Create the filters of header.filters a page lacks.")
    args = parser.parse_args()
    changed = 0
    try:
        config = load_config()
        header = {**DEFAULTS["header"], **config["header"]}
        pages = []
        for path in sorted((args.report / "definition" / "pages").glob("*/page.json")):
            page = json.loads(path.read_text(encoding="utf-8-sig"))
            if page.get("visibility") != "HiddenInViewMode":
                pages.append((path, page, [Item(p) for p in sorted(path.parent.glob("visuals/*/visual.json"))]))
        if not pages:
            raise ValueError("không tìm thấy trang nào; cần thư mục .Report ở định dạng PBIR")
        tabs = len(pages)
        wide = [entry for entry in pages if entry[1]["width"] >= MIN_PAGE_WIDTH]
        parts = [find_parts(items, page["width"], config.update_measures()) for _, page, items in wide]
        logo: Optional[Template] = None
        if header["logo"]:
            resource = register_image(args.report, config.root / header["logo"]["path"], args.apply)
            logo = (logo_visual(resource), header["logo"]["width"], header["logo"]["height"])
        else:
            source = next((p["logo"] for p in parts if p["logo"]), None)
            if source:
                logo = (source.data["visual"], source.position["width"], source.position["height"])
        navigation = next((p["navigation"].data["visual"] for p in parts if p["navigation"]), None)
        new_filters = sync_groups(args.report, header["filters"]) if args.add_filters else None

        for path, page, items in wide:
            if args.page and args.page.casefold() != page["displayName"].casefold():
                continue
            height = page["height"]
            created, problem, missing = build_header(
                path.parent, page, items, config, tabs, logo, navigation, new_filters)
            if missing:
                print(f"  NHẮC {page['displayName']}: trang không có bộ lọc {', '.join(missing)} (thêm bằng --add-filters)")
            if problem:
                print(f"  NHẮC {page['displayName']}: bỏ qua, {problem}")
                continue
            moved = [i for i in items + created if i.data != i.original]
            if not moved:
                continue
            changed += 1
            print(f"\n[{page['displayName']}] {len(moved)} visual thay đổi, trang cao {height:g} -> {page['height']:g} px")
            for item in sorted(moved, key=lambda i: (i.position["y"], i.position["x"])):
                print(f"  {describe(item)}")
                if args.apply:
                    item.path.parent.mkdir(parents=True, exist_ok=True)
                    item.path.write_text(json.dumps(item.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
            if args.apply and page["height"] != height:
                path.write_text(json.dumps(page, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ConfigError, ValueError, KeyError) as error:
        print(f"Không dựng được đầu trang: {error}", file=sys.stderr)
        return 2
    print(f"\n{'Đã ghi' if args.apply else 'Mới xem trước, chưa ghi:'} {changed} trang.")
    if args.apply and changed and config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
