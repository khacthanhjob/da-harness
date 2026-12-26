"""Keep tables and matrices inside their frame, without a horizontal scroll bar (rule L14).

Usage: python harness/scripts/fit_tables.py <Name.Report> [--apply]

A table whose columns are wider than its frame gets column widths that add up to the frame, and headers that wrap.
Tables that fit keep their settings. A matrix with a field across its columns grows with the data, so it is only
reported: put that field on the rows, or show fewer values of it.
Widths of columns without a setting are estimated from the header and the font size; check a screenshot afterwards.
Without --apply it only lists the tables. With --apply the change also appears in the open Power BI Desktop
(setting `autoReload`).
Exit code: 0 = done or nothing to change, 1 = tables to change, 2 = cannot read the report.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, NamedTuple, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_bridge import apply_changes  # noqa: E402
from pair_columns import TABLES, set_column  # noqa: E402
from project_config import ConfigError, load_config  # noqa: E402
from report_fonts import literal_value  # noqa: E402
from sync_layout import set_property  # noqa: E402

SCROLL_BAR = 20  # the vertical one, with its margin
CELL_PADDING = 12
CHARACTER = 0.47  # average width of a character, as a share of the font size
NUMBER = 80  # px; room for 8 digits
MIN_TEXT, TEXT = 90, 150  # a column of names


class Column(NamedTuple):
    ref: str
    width: float  # as set, or else estimated
    least: float  # with a wrapped header


class Fit(NamedTuple):
    problem: str  # "", "wide" (can be fitted), "crowded" (too many columns) or "open" (a field across the columns)
    room: float
    columns: List[Column]


def setting(groups: Dict[str, Any], name: str, prop: str, column: Optional[str] = None) -> Any:
    selector = {"metadata": column} if column else None
    values = [literal_value(entry["properties"][prop]) for entry in groups.get(name, [])
              if prop in entry.get("properties", {}) and entry.get("selector") == selector]
    return values[-1] if values else None


def number_setting(groups: Dict[str, Any], name: str, prop: str, default: float, column: Optional[str] = None) -> float:
    value = setting(groups, name, prop, column)
    return float(value) if isinstance(value, (int, float)) and not isinstance(value, bool) else default


def measure_table(visual: Dict[str, Any], width: float) -> Fit:
    objects, containers = visual.get("objects", {}), visual.get("visualContainerObjects", {})
    roles = visual.get("query", {}).get("queryState", {})
    fields = {role: [p for p in state.get("projections", []) if not p.get("hidden")] for role, state in roles.items()}
    room = width - SCROLL_BAR - sum(number_setting(containers, "padding", side, 5) for side in ("left", "right"))
    if fields.get("Columns"):
        return Fit("open", room, [])
    rows = fields.get("Rows", [])
    if setting(objects, "general", "layout") not in ("Tabular", "Outline"):
        rows = rows[:1]  # all levels share one column
    letter = CHARACTER * number_setting(objects, "columnHeaders", "fontSize", 10) * 4 / 3
    # Power BI uses the default width only for columns of a fixed width.
    fixed = setting(objects, "columnHeaders", "columnAdjustment") == "fixedWidth"
    default = number_setting(objects, "columnHeaders", "defaultColumnWidth", 0) if fixed else 0
    columns = []
    for item in rows + fields.get("Values", []):
        name = item.get("displayName") or item.get("nativeQueryRef") or item["queryRef"].split(".")[-1]
        text = "Column" in item.get("field", {})
        least = max(MIN_TEXT if text else NUMBER, max(map(len, name.split()), default=0) * letter + CELL_PADDING)
        natural = max(TEXT if text else NUMBER, len(name) * letter + CELL_PADDING)
        own = number_setting(objects, "columnWidth", "value", 0, item["queryRef"])
        columns.append(Column(item["queryRef"], own or default or natural, min(least, own) if own else least))
    if sum(c.width for c in columns) <= room:
        return Fit("", room, columns)
    return Fit("crowded" if sum(c.least for c in columns) > room else "wide", room, columns)


def fit_table(visual: Dict[str, Any], width: float) -> Fit:
    """Set the widths of a table that is too wide; returns what was found."""
    fit = measure_table(visual, width)
    if fit.problem != "wide":
        return fit
    # Every column gets its least width; what is left goes to the columns that want more, in proportion.
    least = sum(c.least for c in fit.columns)
    share = (fit.room - least) / sum(c.width - c.least for c in fit.columns)
    objects = visual.setdefault("objects", {})
    for column in fit.columns:
        value = int(column.least + share * (column.width - column.least))
        set_column(objects, "columnWidth", column.ref, {"value": value})
    set_property(objects, "columnHeaders", "wordWrap", True)
    return fit


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--apply", action="store_true", help="Write the changes.")
    args = parser.parse_args()
    try:
        config = load_config()
        files = sorted((args.report / "definition" / "pages").glob("*/visuals/*/visual.json"))
        if not files:
            raise ValueError("không tìm thấy visual nào; cần thư mục .Report ở định dạng PBIR")
        total = 0
        for path in files:
            text = path.read_bytes().decode("utf-8-sig")
            container = json.loads(text)
            visual = container.get("visual", {})
            if visual.get("visualType") not in TABLES or container.get("isHidden"):
                continue
            fit = fit_table(visual, container["position"]["width"])
            if not fit.problem:
                continue
            page = json.loads((path.parents[2] / "page.json").read_text(encoding="utf-8-sig"))["displayName"]
            needed = sum(c.width for c in fit.columns)
            print(f"  {page} / {path.parent.name}: " + {
                "wide": f"cần khoảng {needed:.0f} px, khung có {fit.room:.0f} px; chia lại độ rộng cột",
                "crowded": f"quá nhiều cột cho khung {fit.room:.0f} px; hãy bớt cột hoặc nới rộng bảng",
                "open": "có trường trải theo cột nên bảng rộng theo dữ liệu; hãy chuyển trường đó sang hàng",
            }[fit.problem])
            if fit.problem != "wide":
                continue
            total += 1
            if args.apply:
                new = json.dumps(container, indent=2, ensure_ascii=False)
                path.write_bytes((new.replace("\n", "\r\n") if "\r\n" in text else new).encode("utf-8"))
    except (OSError, ConfigError, ValueError, KeyError) as error:
        print(f"Không xử lý được báo cáo: {error}", file=sys.stderr)
        return 2
    if not total:
        print("Không có bảng nào cần chia lại độ rộng cột.")
        return 0
    if not args.apply:
        print(f"{total} bảng rộng hơn khung. Thêm --apply để ghi.")
        return 1
    print(f"Đã ghi {total} bảng.")
    if config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
