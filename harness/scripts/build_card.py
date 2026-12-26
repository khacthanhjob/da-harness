"""Build a KPI card: all measures behind it, then the card visual itself.

For every main measure and every period, creates
  calculation: compared value, difference, difference %
  display:     title of the period (left side of a row), compared value and change
               ("1.2 tỷ (+0.2 tỷ | 17.0% ▲)", next to each other on the right side), color of the change
Compared value and change are numbers: units, sign, rate and arrow come from their dynamic format string.
How they are organized: harness/design/MEASURE_RULES.md

1. Preview, then create the measures in the open report (save with Ctrl+S afterwards):
     python harness/scripts/build_card.py --origin "Measure A=Label A" --origin "Measure B=Label B"
     ... --validate-dax            check the DAX, write nothing
     ... --validate-dax --apply    create the measures
2. Add the card to a page of a .pbip report (PBIR format):
     ... --report "source/<Name>.Report" --page "<page>"
   Then the rows are checked against their main measure (check_card_values.py): exit code 1 = conflicts.

Settings in harness.json: cardPeriods and language (required), cardColors, lowerIsBetter.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path
from typing import Any, Dict, List, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from automate_measures import (  # noqa: E402
    apply_plan_via_mcp,
    generate_measure_plan,
    load_templates,
    validate_plan_dax_via_mcp,
)
from check_card_values import check_cards, report_findings  # noqa: E402
from desktop_bridge import apply_changes  # noqa: E402
from extract_model import connect_to_model, extract_full_model  # noqa: E402
from pbi_mcp_client import PowerBIMCPClient  # noqa: E402
from project_config import ConfigError, ProjectConfig, load_config  # noqa: E402
from read_pbix import load_model  # noqa: E402
from report_refs import load_refs  # noqa: E402

CARD_LAYERS = ["period", "diff", "diff_pct", "title", "compare", "change", "color"]
VISUAL_SCHEMA = "https://developer.microsoft.com/json-schemas/fabric/item/report/definition/visualContainer/2.4.0/schema.json"
MARGIN = 24
# Fits the default font sizes: the main value with its name, then one row per period.
CARD_BASE_HEIGHT, CARD_ROW_HEIGHT = 96, 22
# Without these, themes leave wide margins and a gap above the rows.
CARD_SPACE: Dict[str, Dict[str, Any]] = {
    "padding": {
        "paddingSelection": "Custom", "paddingIndividual": True,
        "topMargin": 10, "bottomMargin": 10, "leftMargin": 14, "rightMargin": 14,
    },
    "spacing": {"verticalSpacing": 0},
    "referenceLabelLayout": {
        "customizePadding": True, "paddingBeforeDivider": 2, "paddingAfterDivider": 4, "labelSpace": 2,
    },
}
# Width of the compared value, in % of the row. Power BI gives the period and the change equal halves of the rest,
# so a wider value cuts off the change.
VALUE_AREA = 15


def plan_cards(
    model: Dict[str, Any], origins: List[str], periods: List[str], config: ProjectConfig, overwrite: bool = False
) -> Dict[str, Any]:
    """One plan for all cards; measures shared by cards, such as titles, appear once."""
    measures: Dict[str, Dict[str, Any]] = {}
    cards = []
    for origin in origins:
        plan = generate_measure_plan(
            model, origin, load_templates(config.templates_path), periods, CARD_LAYERS,
            style=config["style"], label_table=config["labelTable"], date_col=config["dateColumn"],
            yoy_mode=config["yoyMode"], max_date_measure=config["maxDateMeasure"], overwrite=overwrite,
            colors=config["cardColors"], lower_is_better=config.names("lowerIsBetter"),
            language=config["language"],
        )
        for measure in plan["measures"]:
            measures.setdefault(measure["name"].lower(), measure)
        cards.append({
            "origin": plan["originMeasure"],
            "periods": [
                {m["layerKey"]: m["name"] for m in plan["measures"] if m["period"] == period} for period in periods
            ],
        })
    planned = sorted(measures.values(), key=lambda m: m["creationStep"])
    actions = [m["action"] for m in planned]
    return {
        "originMeasure": ", ".join(card["origin"] for card in cards),
        "style": config["style"],
        "summary": {
            "toCreate": actions.count("create"), "toUpdate": actions.count("update"),
            "toSkipExisting": actions.count("skip"),
        },
        "measures": planned,
        "cards": cards,
    }


def literal(value: Any) -> Dict[str, Any]:
    if isinstance(value, bool):
        text = str(value).lower()
    elif isinstance(value, (int, float)):
        text = f"{value}D"
    else:
        text = "'" + value.replace("'", "''") + "'"
    return {"expr": {"Literal": {"Value": text}}}


def literals(values: Dict[str, Any]) -> Dict[str, Any]:
    return {name: literal(value) for name, value in values.items()}


def card_visual(
    cards: List[Dict[str, Any]], labels: List[str], tables: Dict[str, str], position: Dict[str, float]
) -> Dict[str, Any]:
    """PBIR visual.json with one tile per main measure and one reference label per period."""

    def field(name: str) -> Dict[str, Any]:
        return {"Measure": {"Expression": {"SourceRef": {"Entity": tables[name.lower()]}}, "Property": name}}

    def bound(name: str) -> Dict[str, Any]:
        return {"expr": field(name)}

    projections = []
    references: Dict[str, List[Dict[str, Any]]] = {
        "referenceLabel": [], "referenceLabelTitle": [],
        # Power BI puts the detail right next to the value. Without the transparency it gets a grey background.
        "referenceLabelDetail": [{
            # Display units would scale the numbers a second time.
            "properties": literals(
                {"show": True, "detailTransparency": 100, "detailDisplayUnits": 1, "showBlankAs": " "}),
            "selector": {"id": "default"},
        }],
        "referenceLabelValue": [{
            "properties": literals({"valueDisplayUnits": 1, "showBlankAs": "–"}), "selector": {"id": "default"},
        }],
    }
    for card, label in zip(cards, labels):
        origin = card["origin"]
        query_ref = f"{tables[origin.lower()]}.{origin}"
        projections.append(
            {"field": field(origin), "queryRef": query_ref, "nativeQueryRef": origin, "displayName": label}
        )
        for order, names in enumerate(card["periods"]):
            fixed = {"metadata": query_ref, "id": "field-" + short_id(query_ref, names["period"])}
            # Values that come from a measure need a selector that covers the data.
            data = {"data": [{"dataViewWildcard": {"matchingOption": 0}}], **fixed}
            references["referenceLabel"].append(
                {"properties": {"value": bound(names["compare"])}, "selector": {**data, "order": order}}
            )
            references["referenceLabelTitle"] += [
                {"properties": {"titleContentType": literal("custom")}, "selector": fixed},
                {"properties": {"titleText": bound(names["title"])}, "selector": data},
            ]
            references["referenceLabelDetail"].append({
                "properties": {
                    "detailValue": bound(names["change"]),
                    "detailFontColor": {"solid": {"color": bound(names["color"])}},
                },
                "selector": data,
            })
    default = {"id": "default"}
    return {
        "$schema": VISUAL_SCHEMA,
        "name": "card" + short_id(*(card["origin"] for card in cards)),
        "position": position,
        "visual": {
            "visualType": "cardVisual",
            "query": {"queryState": {"Data": {"projections": projections}}},
            "objects": {
                "layout": [{"properties": {
                    "style": literal("Cards"),
                    "maxTiles": {"expr": {"Literal": {"Value": f"{len(cards)}L"}}},
                }}],
                "divider": [{"properties": {"show": literal(False)}, "selector": default}],
                "padding": [{"properties": literals(CARD_SPACE["padding"]), "selector": default}],
                "spacing": [{"properties": literals(CARD_SPACE["spacing"]), "selector": default}],
                "referenceLabelLayout": [{
                    "properties": {
                        **literals(CARD_SPACE["referenceLabelLayout"]),
                        "style": literal("tabular"), "arrangement": literal("rows"), "valueArea": literal(VALUE_AREA),
                    },
                    "selector": default,
                }],
                **references,
            },
            "visualContainerObjects": {
                "title": [{"properties": {"show": literal(False)}}],
                "general": [{"properties": {"altText": literal(
                    "Thẻ chỉ số: " + ", ".join(labels) + ", kèm giá trị so sánh và phần trăm thay đổi."
                )}}],
            },
        },
    }


def short_id(*parts: str) -> str:
    return hashlib.sha256("\n".join(parts).encode("utf-8")).hexdigest()[:16]


def find_page(report: Path, name: str) -> Path:
    names = []
    for path in sorted((report / "definition" / "pages").glob("*/page.json")):
        page = json.loads(path.read_text(encoding="utf-8-sig"))
        names.append(page["displayName"])
        if page["displayName"].casefold() == name.casefold():
            return path
    if not names:
        raise ValueError(f"{report} không phải thư mục .Report định dạng PBIR (thiếu definition/pages)")
    raise ValueError(f'không có trang "{name}". Các trang: {", ".join(names)}')


def add_card(
    report: Path, page_name: str, plan: Dict[str, Any], labels: List[str], place: Dict[str, float]
) -> Path:
    """Write the card; running again for the same measures updates it and keeps its place on the page."""
    missing = [m["name"] for m in plan["measures"] if m["action"] == "create"]
    if missing:
        raise ValueError("model chưa có các measure sau, hãy chạy với --apply rồi lưu trước: " + ", ".join(missing))
    page_file = find_page(report, page_name)
    page = json.loads(page_file.read_text(encoding="utf-8-sig"))
    tables = {m["name"].lower(): m["tableName"] for m in plan["measures"]} | plan["originTables"]
    visual = card_visual(plan["cards"], labels, tables, {})
    path = page_file.parent / "visuals" / visual["name"] / "visual.json"
    if path.is_file():
        position = json.loads(path.read_text(encoding="utf-8-sig"))["position"]
    else:
        used = [json.loads(p.read_text(encoding="utf-8-sig"))["position"].get("z", 0)
                for p in page_file.parent.glob("visuals/*/visual.json")]
        position = {
            "x": MARGIN, "y": MARGIN, "z": max(used, default=0) + 1,
            "width": page["width"] - 2 * MARGIN, "height": CARD_BASE_HEIGHT + CARD_ROW_HEIGHT * max(len(card["periods"]) for card in plan["cards"]),
        }
    visual["position"] = {**position, **place}
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(visual, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path


def print_plan(plan: Dict[str, Any]) -> None:
    action = {m["name"]: m["action"] for m in plan["measures"]}
    marks = {"create": "tạo mới", "update": "cập nhật", "skip": "đã có"}
    for card in plan["cards"]:
        print(f"\n[{card['origin']}]")
        for names in card["periods"]:
            for layer, name in names.items():
                print(f"  {marks[action[name]]:<9} {layer:<9} {name}")
    print()


def parse_origin(text: str) -> Tuple[str, str]:
    """'measure=label' -> both; without a label, use the measure name without '#'."""
    name, _, label = text.partition("=")
    return name.strip(), label.strip() or name.strip().lstrip("# ")


def run_in_desktop(plan: Dict[str, Any], instance: str, validate: bool, apply: bool) -> None:
    with PowerBIMCPClient(readonly=not apply) as client:
        connect_to_model(client, target_name=instance, wait_seconds=15)
        if validate:
            result = validate_plan_dax_via_mcp(client, plan)
            print(json.dumps(result.get("validationResult", result), indent=2, ensure_ascii=False))
        if apply:
            print(json.dumps(apply_plan_via_mcp(client, plan), indent=2, ensure_ascii=False))
            print("Xong. Nhấn Ctrl+S trong Power BI Desktop để lưu.")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    try:
        config = load_config()
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--origin", action="append", required=True, type=parse_origin, metavar="MEASURE=LABEL",
                        help="Main measure and its label on the card. Repeat for more tiles.")
    parser.add_argument("--periods", default=",".join(config["cardPeriods"]))
    parser.add_argument("--instance", default=config["reportName"], help="Power BI Desktop window name.")
    parser.add_argument("--model", type=Path, help="Preview from a .pbix or semantic_model.json instead.")
    parser.add_argument("--overwrite", action="store_true", help="Update measures that already exist.")
    parser.add_argument("--validate-dax", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Create the measures in Power BI Desktop.")
    parser.add_argument("--report", type=Path, help="PBIR .Report folder to add the card to.")
    parser.add_argument("--page", help="Display name of the page.")
    for name in ("x", "y", "width", "height"):
        parser.add_argument(f"--{name}", type=float)
    args = parser.parse_args()
    if bool(args.report) != bool(args.page):
        parser.error("--report and --page go together.")
    if args.report and args.apply:
        parser.error("Run --apply first and save with Ctrl+S, then run again with --report.")
    if args.model and (args.apply or args.validate_dax):
        parser.error("--model is for previews; --apply and --validate-dax need Power BI Desktop.")

    try:
        model = load_model(args.model) if args.model else extract_full_model(
            target_name=args.instance, output_json=config.output_dir / "semantic_model.json", wait_seconds=15)
        origins = [name for name, _ in args.origin]
        periods = [p.strip() for p in args.periods.split(",") if p.strip()]
        plan = plan_cards(model, origins, periods, config, args.overwrite)
        plan["originTables"] = {m["name"].lower(): m["tableName"] for m in model["measures"]}
        print_plan(plan)
        if args.report:
            place = {k: getattr(args, k) for k in ("x", "y", "width", "height") if getattr(args, k) is not None}
            path = add_card(args.report, args.page, plan, [label for _, label in args.origin], place)
            print(f"Đã ghi card vào {path}")
            if config["autoReload"]:
                print(apply_changes(args.report)[1])
            if args.model:
                print("Chưa kiểm tra ngữ nghĩa: cần báo cáo đang mở. Chạy check_card_values.py khi đã mở.")
                return 0
            return report_findings(*check_cards(model, load_refs(args.report), config, args.instance, args.page))
        if args.validate_dax or args.apply:
            run_in_desktop(plan, args.instance, args.validate_dax, args.apply)
    except (OSError, ValueError, RuntimeError) as error:
        print(f"Không tạo được card: {error}", file=sys.stderr)
        return 1
    if not args.apply:
        print("Mới xem trước, chưa ghi gì. Thêm --apply để tạo measure.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
