"""Show up to which day the data goes, between the header and the content of every page (rule D1).

  "Dữ liệu mới nhất: 24/12/2026 (2 ngày trước)"

Usage:
  python harness/scripts/update_line.py <Name.Report>             # preview: measures and pages
  python harness/scripts/update_line.py <Name.Report> --measures  # create the measures in the open Power BI Desktop
  python harness/scripts/update_line.py <Name.Report> --apply     # put the line on the pages (save the measures first)

Settings in harness.json, under `updateLine`:
  corner ("left" or "right"), y (null = middle of the gap below the header, so run
  header_rows.py first), width, height; the side margin is header.x
  lines: [{"measure": "<Table>.<Measure>", "dates": ["<Table>[<Column>]", ...], "label": "...", "pages": ["<page>"]}]
A line without `pages` is for every page that no other line names. With several `dates`, the oldest of their last days
is shown, so the line never promises more than every source has. `dates` can be left out for a measure that exists.
Date columns may be dates or whole numbers such as 20261224. Pages without data, tooltips and hidden pages are skipped.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from automate_measures import apply_plan_via_mcp, validate_plan_dax_via_mcp  # noqa: E402
from desktop_bridge import apply_changes  # noqa: E402
from extract_model import connect_to_model  # noqa: E402
from header_gap import header_and_body  # noqa: E402
from pbi_mcp_client import PowerBIMCPClient  # noqa: E402
from project_config import DEFAULTS, ConfigError, ProjectConfig, load_config  # noqa: E402
from sync_layout import (  # noqa: E402
    BACKGROUND_TYPES, FILTER_TYPES, MIN_PAGE_WIDTH, Item, bare, field_of, literal, new_item)

TEXTS = {
    "vi": {"label": "Dữ liệu mới nhất", "today": "hôm nay", "one": "1 ngày trước", "many": "ngày trước"},
    "en": {"label": "Latest data", "today": "today", "one": "1 day ago", "many": "days ago"},
}
WHOLE_NUMBER = {"int64", "integer", "whole number"}


def split_column(reference: str) -> Tuple[str, str]:
    match = re.fullmatch(r"\s*'?([^'\[]+?)'?\s*\[([^\]]+)\]\s*", reference)
    if not match:
        raise ConfigError(f"updateLine: {reference} không đúng dạng Table[Column]")
    return match[1], match[2]


def measure_dax(line: Dict[str, Any], model: Dict[str, Any], language: Optional[str]) -> str:
    text = TEXTS.get(language or "vi", TEXTS["en"])
    types = {(c["tableName"].lower(), c["name"].lower()): str(c.get("dataType", "")).lower() for c in model["columns"]}
    days = []
    for reference in line["dates"]:
        table, column = split_column(reference)
        kind = types.get((table.lower(), column.lower()))
        if kind is None:
            raise ConfigError(f"updateLine: model không có cột {reference}")
        last = f"CALCULATE(MAX('{table}'[{column}]), REMOVEFILTERS())"
        if kind in WHOLE_NUMBER:
            last = f"VAR k = {last} RETURN IF(k, DATE(INT(k / 10000), MOD(INT(k / 100), 100), MOD(k, 100)))"
            last = f"({last})"
        days.append(last)
    sources = ",\n        ".join(days)
    label = str(line.get("label") or text["label"]).replace('"', '""')
    return f'''VAR last_day =
    MINX({{
        {sources}
    }}, [Value])
VAR age = DATEDIFF(last_day, TODAY(), DAY)
VAR age_text =
    SWITCH(
        TRUE(),
        age < 0, "",
        age = 0, " ({text["today"]})",
        age = 1, " ({text["one"]})",
        " (" & age & " {text["many"]})"
    )
RETURN
"{label}: " & IF(ISBLANK(last_day), "–", FORMAT(last_day, "Short Date", USERCULTURE()) & age_text)'''


def plan_measures(lines: List[Dict[str, Any]], model: Dict[str, Any], config: ProjectConfig) -> Dict[str, Any]:
    known = {(m["tableName"].lower(), m["name"].lower()) for m in model["measures"]}
    measures = []
    for line in lines:
        table, _, name = line["measure"].partition(".")
        exists = (table.lower(), name.lower()) in known
        if not line.get("dates"):
            if not exists:
                raise ConfigError(f"updateLine: chưa có measure {line['measure']}; khai báo dates để tạo")
            continue
        measures.append({
            "tableName": table, "name": name, "action": "skip" if exists else "create", "creationStep": 1,
            "expression": measure_dax(line, model, config["language"]), "displayFolder": "Update",
            "description": "Last day with data, whatever the filters.", "formatString": "", "formatStringExpression": "",
        })
    return {"originMeasure": "", "measures": measures}


def line_for(page: str, lines: List[Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    named = [line for line in lines if page.casefold() in {p.casefold() for p in line.get("pages") or []}]
    return next(iter(named or [line for line in lines if not line.get("pages")]), None)


def line_visual(measure: str, corner: str, size: float, family: Optional[str], color: str) -> Dict[str, Any]:
    value = {"fontSize": literal(size), "horizontalAlignment": literal(corner),
             "bold": literal(False), "fontColor": {"solid": {"color": literal(color)}}}
    if family:
        value["fontFamily"] = literal(family)
    default = {"id": "default"}
    no_padding = {"paddingSelection": "Custom", "paddingIndividual": True,
                  "topMargin": 0, "bottomMargin": 0, "leftMargin": 0, "rightMargin": 0}
    return {
        "visualType": "cardVisual",
        "query": {"queryState": {"Data": {"projections": [field_of(measure, "Measure")]}}},
        "objects": {
            "value": [{"properties": value, "selector": default}],
            "label": [{"properties": {"show": literal(False)}, "selector": default}],
            "outline": [{"properties": {"show": literal(False)}, "selector": default}],
            "fillCustom": [{"properties": {"show": literal(False), "transparency": literal(100)}, "selector": default}],
            "layout": [{"properties": {"backgroundShow": literal(False)}}],
            "padding": [{"properties": {k: literal(v) for k, v in no_padding.items()}, "selector": default}],
        },
        "visualContainerObjects": {
            **bare(measure.partition(".")[2]),
            "border": [{"properties": {"show": literal(False)}}],
            "padding": [{"properties": {side: literal(0) for side in ("top", "bottom", "left", "right")}}],
        },
    }


def place_line(page_dir: Path, page: Dict[str, Any], config: ProjectConfig) -> Tuple[Optional[Item], str]:
    """The line of a page, new or moved, and why there is none."""
    settings = {**DEFAULTS["updateLine"], **config["updateLine"]}
    header = {**DEFAULTS["header"], **config["header"]}
    if page["width"] < MIN_PAGE_WIDTH or page.get("visibility") == "HiddenInViewMode":
        return None, ""
    items = [Item(path) for path in sorted(page_dir.glob("visuals/*/visual.json"))]
    shown = [i for i in items if "visual" in i.data and not i.data.get("isHidden")]
    lines = [i for i in shown if len(i.fields) == 1 and i.fields[0] in config.update_measures()]
    if not any(i.fields and i.type not in FILTER_TYPES for i in shown if i not in lines):
        return None, "chưa có dữ liệu trên trang"
    line = line_for(page["displayName"], settings["lines"])
    if line is None:
        return None, "chưa khai báo dòng cập nhật cho trang này"
    size = {**DEFAULTS["fontSizes"], **config["fontSizes"]}["updateText"] or DEFAULTS["fontSizes"]["updateText"]
    visual = line_visual(line["measure"], settings["corner"], size, config["fontFamily"], config["cardColors"]["neutral"])
    z = max((int(i.position.get("z", 0)) for i in items), default=0) + 1
    item = lines[0] if lines else new_item(page_dir, "update", visual, z)
    item.data["visual"] = visual
    width, height = settings["width"], settings["height"]
    x = header["x"] if settings["corner"] == "left" else page["width"] - header["x"] - width
    y = settings["y"]
    if y is None:
        found = header_and_body([(i.type, i.position["y"], i.position["y"] + i.position["height"])
                                 for i in shown if i not in lines and "parentGroupName" not in i.data])
        bottom = found[0] if found else header["y"] + header["height"]
        y = bottom + (config["headerGap"] - height) / 2
    item.place(x, y, width, height)
    for other in shown:
        p = other.position
        if (other is not item and other not in lines and other.free and other.type not in BACKGROUND_TYPES
                and min(x + width, p["x"] + p["width"]) - max(x, p["x"]) > 1
                and min(y + height, p["y"] + p["height"]) - max(y, p["y"]) > 1):
            return None, f"chỗ đó đang có {other.type}; đổi corner, y hoặc width trong updateLine"
    return item, ""


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--model", type=Path, default=Path("output/semantic_model.json"))
    group = parser.add_mutually_exclusive_group()
    group.add_argument("--measures", action="store_true", help="Create the measures in Power BI Desktop.")
    group.add_argument("--apply", action="store_true", help="Write the visuals.")
    args = parser.parse_args()
    try:
        config = load_config()
        lines = {**DEFAULTS["updateLine"], **config["updateLine"]}["lines"]
        if not lines:
            raise ConfigError("chưa khai báo updateLine.lines trong harness.json")
        model = json.loads(args.model.read_text(encoding="utf-8"))
        plan = plan_measures(lines, model, config)
        new = [m for m in plan["measures"] if m["action"] == "create"]
        if args.measures:
            if not new:
                print("Các measure đã có.")
                return 0
            with PowerBIMCPClient(readonly=False) as client:
                connect_to_model(client, target_name=config["reportName"], wait_seconds=15)
                validate_plan_dax_via_mcp(client, plan)
                apply_plan_via_mcp(client, plan)
            print(f"Đã tạo {len(new)} measure. Nhấn Ctrl+S trong Power BI Desktop, chạy lại extract_model.py rồi --apply.")
            return 0
        if new and args.apply:
            raise ConfigError(f"chưa có measure {', '.join(m['name'] for m in new)}; chạy --measures trước")
        for measure in new:
            print(f"Measure mới {measure['tableName']}[{measure['name']}]:\n{measure['expression']}\n")
        pages = sorted((args.report / "definition" / "pages").glob("*/page.json"))
        if not pages:
            raise ValueError("không tìm thấy trang nào; cần thư mục .Report ở định dạng PBIR")
        total = 0
        for path in pages:
            page = json.loads(path.read_text(encoding="utf-8-sig"))
            item, reason = place_line(path.parent, page, config)
            if reason:
                print(f"  NHẮC {page['displayName']}: bỏ qua, {reason}")
            if item is None or item.data == item.original:
                continue
            total += 1
            print(f"  {page['displayName']}: {'thêm' if item.original is None else 'sửa'} dòng cập nhật")
            if args.apply:
                item.path.parent.mkdir(parents=True, exist_ok=True)
                item.path.write_text(json.dumps(item.data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ConfigError, ValueError, KeyError, RuntimeError) as error:
        print(f"Không thêm được dòng cập nhật: {error}", file=sys.stderr)
        return 2
    print(f"{'Đã ghi' if args.apply else 'Mới xem trước, chưa ghi:'} {total} trang.")
    if args.apply and total and config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
