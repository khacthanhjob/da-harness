"""Order the filters at the top of every page: buttons, then dropdowns, and date filters in the right corner (rule L9).

Only positions change; sizes and selections are kept, and so is the order inside each group. Page navigation in
the same row goes right before the date filters. A page where the row does not fit is left as it is.

Usage: python harness/scripts/filter_row.py <Name.Report> [--apply] [--page <page>]
Without --apply it only lists the changes. Settings in harness.json: visualGap, header.x (side margin) and
dateColumn (every filter on a column of that table counts as a date filter).
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Collection, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_bridge import apply_changes  # noqa: E402
from project_config import DEFAULTS, ConfigError, ProjectConfig, load_config  # noqa: E402
from sync_layout import BACKGROUND_TYPES, FILTER_TYPES, MIN_PAGE_WIDTH, Item  # noqa: E402

NAVIGATION_TYPES = {"pageNavigator", "bookmarkNavigator"}
KINDS = ["button", "dropdown", "date"]  # left to right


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


def kind_of(item: Item, dates: str) -> str:
    return filter_kind(item.type, item.data["visual"].get("objects", {}), next(iter(item.fields), ""), dates)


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


def arrange(width: float, items: List[Item], gap: float, margin: float, dates: str,
            update_measures: Collection[str] = ()) -> Optional[str]:
    """Place the header filters. Returns why a row was left as it is, if one was."""
    free = [i for i in items if i.free and not (len(i.fields) == 1 and i.fields[0] in update_measures)]
    movable = FILTER_TYPES | NAVIGATION_TYPES
    top = min((i.position["y"] for i in free if i.type not in movable | BACKGROUND_TYPES), default=None)
    if top is None:
        return None
    header = [i for i in free if i.position["y"] + i.position["height"] <= top + 1]
    for row in rows_of([i for i in header if i.type in movable],
                       lambda i: i.position["y"], lambda i: i.position["height"]):
        groups: Dict[str, List[Item]] = {kind: [] for kind in ("button", "dropdown", "navigation", "date")}
        for item in sorted(row, key=lambda i: i.position["x"]):
            groups["navigation" if item.type in NAVIGATION_TYPES else kind_of(item, dates)].append(item)
        if len(row) == len(groups["navigation"]):
            continue

        def size(group: List[Item]) -> float:
            return sum(i.position["width"] for i in group) + gap * (len(group) - 1)

        used = [group for group in groups.values() if group]
        left = min(i.position["x"] for i in row)
        right = width - margin
        between = 2 * gap  # groups stand further apart than the filters inside one
        if len(used) > 1:
            between = min(between, (right - left - sum(map(size, used))) / (len(used) - 1))
        if between < gap or size(used[0]) > right - left:
            return "hàng bộ lọc không đủ chỗ; hãy bớt hoặc thu hẹp bộ lọc"
        places: Dict[int, float] = {}
        x = left
        for group in (groups["button"], groups["dropdown"]):
            for item in group:
                places[id(item)] = x
                x += item.position["width"] + gap
            x += between - gap if group else 0
        x = right
        for group in (groups["date"], groups["navigation"]):
            for item in reversed(group):
                x -= item.position["width"]
                places[id(item)] = x
                x -= gap
            x -= between - gap if group else 0
        for item in row:
            start, p = places[id(item)], item.position
            for other in header:
                o = other.position
                if (other not in row and o["x"] < start + p["width"] and start < o["x"] + o["width"]
                        and o["y"] < p["y"] + p["height"] and p["y"] < o["y"] + o["height"]
                        and not (o["x"] < p["x"] + p["width"] and p["x"] < o["x"] + o["width"])):
                    return f"{other.type} nằm ở chỗ của bộ lọc"
        filters = [i for kind in KINDS for i in groups[kind]]
        orders = sorted(i.position["tabOrder"] for i in filters if "tabOrder" in i.position)
        for item in row:
            item.position["x"] = round(places[id(item)], 2)
        if len(orders) == len(filters):  # the Tab key follows the reading order
            for item, order in zip(filters, orders):
                item.position["tabOrder"] = order
    return None


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--apply", action="store_true", help="Write the changes.")
    parser.add_argument("--page", help="Only this page.")
    args = parser.parse_args()
    changed = 0
    try:
        config = load_config()
        margin = {**DEFAULTS["header"], **config["header"]}["x"]
        pages = sorted((args.report / "definition" / "pages").glob("*/page.json"))
        if not pages:
            raise ValueError("không tìm thấy trang nào; cần thư mục .Report ở định dạng PBIR")
        for path in pages:
            page = json.loads(path.read_text(encoding="utf-8-sig"))
            if page["width"] < MIN_PAGE_WIDTH or page.get("visibility") == "HiddenInViewMode":
                continue
            if args.page and args.page.casefold() != page["displayName"].casefold():
                continue
            items = [Item(p) for p in sorted(path.parent.glob("visuals/*/visual.json"))]
            problem = arrange(page["width"], items, config["visualGap"], margin, date_table(config),
                              config.update_measures())
            if problem:
                print(f"  NHẮC {page['displayName']}: {problem}")
            moved = [i for i in items if i.data != i.original]
            if not moved:
                continue
            changed += 1
            print(f"  {page['displayName']}:")
            for item in sorted(moved, key=lambda i: i.position["x"]):
                name = next(iter(item.fields), item.type)
                print(f"    {name}: x {item.original['position']['x']:g} -> {item.position['x']:g}")
                if args.apply:
                    item.path.write_text(json.dumps(item.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ConfigError, ValueError, KeyError) as error:
        print(f"Không xếp được bộ lọc: {error}", file=sys.stderr)
        return 2
    print(f"{'Đã ghi' if args.apply else 'Mới xem trước, chưa ghi:'} {changed} trang.")
    if args.apply and changed and config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
