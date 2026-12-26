"""Keep a column that adds meaning to the measure before it close to that measure, in tables and matrices.

Usage: python harness/scripts/pair_columns.py <Name.Report> [--model output/semantic_model.json] [--apply]

A companion is a percentage right behind a measure and calculated from that measure alone, such as its share
of the total or its change against another period. It becomes narrow and left-aligned; the measure before it
is right-aligned, so that the two numbers stand next to each other. Everything else keeps its settings.
Without --apply it only lists the columns. With --apply the change also appears in the open Power BI Desktop
(setting `autoReload`).
Exit code: 0 = done or nothing to change, 1 = columns to change, 2 = cannot read the report or the model.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterator, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_model import dependencies  # noqa: E402
from desktop_bridge import apply_changes  # noqa: E402
from project_config import ConfigError, ProjectConfig, load_config  # noqa: E402
from report_fonts import literal_value  # noqa: E402
from report_refs import measure_names  # noqa: E402

TABLES = {"tableEx", "pivotTable"}
# Header and totals follow the alignment of the numbers.
WHOLE_COLUMN = {"styleHeader": True, "styleTotal": True, "styleSubtotals": True}

# Changes a visual and returns the query references of the columns it changed.
Change = Callable[[Dict[str, Any]], Set[str]]


class Model:
    def __init__(self, model: Dict[str, Any]):
        self.uses, _ = dependencies(model)
        self.formats = {m["name"]: m.get("formatString") or "" for m in model["measures"]}

    def only_from(self, name: str, main: str) -> bool:
        """Whether every path from `name` down to the data goes through `main`."""
        todo, seen, reached = [name], set(), False
        while todo:
            current = todo.pop()
            if current == main:
                reached = True
            elif current not in seen:
                seen.add(current)
                if not self.uses.get(current):
                    return False
                todo += self.uses[current]
        return reached


def is_companion(projection: Dict[str, Any], main: str, model: Model) -> bool:
    names = set(measure_names(projection.get("field")))
    measure = projection.get("field", {}).get("Measure")
    if not measure:  # calculated in the visual itself, such as a share of the total
        return names == {main} and "%" in (projection.get("format") or "%")
    name = measure["Property"]
    percent = "%" in (projection.get("format") or model.formats.get(name, ""))
    return name != main and percent and model.only_from(name, main)


def values_of(visual: Dict[str, Any]) -> List[Dict[str, Any]]:
    return visual.get("query", {}).get("queryState", {}).get("Values", {}).get("projections", [])


def column_pairs(visual: Dict[str, Any], model: Model) -> Iterator[Tuple[str, List[str]]]:
    """(measure, its companions) as query references."""
    main: Optional[Tuple[str, str]] = None
    found: List[str] = []
    for item in values_of(visual):
        if item.get("hidden"):
            continue
        if main and is_companion(item, main[1], model):
            found.append(item["queryRef"])
            continue
        if main and found:
            yield main[0], found
        name = item.get("field", {}).get("Measure", {}).get("Property")
        main, found = ((item["queryRef"], name) if name else None), []
    if main and found:
        yield main[0], found


def literal(value: Any) -> Dict[str, Any]:
    text = f"'{value}'" if isinstance(value, str) else str(value).lower() if isinstance(value, bool) else f"{value:g}D"
    return {"expr": {"Literal": {"Value": text}}}


def set_column(objects: Dict[str, Any], kind: str, column: str, values: Dict[str, Any]) -> bool:
    items = objects.setdefault(kind, [])
    entry = next((i for i in items if i.get("selector") == {"metadata": column}), None)
    if entry is None:
        entry = {"properties": {}, "selector": {"metadata": column}}
        items.append(entry)
    changed = False
    for name, value in values.items():
        if literal_value(entry["properties"].get(name)) != value:
            entry["properties"][name] = literal(value)
            changed = True
    return changed


def pair_columns(visual: Dict[str, Any], model: Model, width: float) -> Set[str]:
    """Format the pairs of a table; returns the columns that changed."""
    if visual.get("visualType") not in TABLES:
        return set()
    changed = set()
    for main, companions in column_pairs(visual, model):
        objects = visual.setdefault("objects", {})
        if set_column(objects, "columnFormatting", main, {"alignment": "Right", **WHOLE_COLUMN}):
            changed.add(main)
        for column in companions:
            aligned = set_column(objects, "columnFormatting", column, {"alignment": "Left", **WHOLE_COLUMN})
            if set_column(objects, "columnWidth", column, {"value": width}) or aligned:
                changed.add(column)
    return changed


def run(description: str, rule: str, prepare: Callable[[ProjectConfig, Model], Change]) -> int:
    """Command line of a script that changes the tables of a report; `prepare` returns what to do with each."""
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=description, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path)
    parser.add_argument("--model", type=Path, default=Path("output/semantic_model.json"))
    parser.add_argument("--apply", action="store_true", help="Write the changes.")
    args = parser.parse_args()
    try:
        config = load_config()
        change = prepare(config, Model(json.loads(args.model.read_text(encoding="utf-8"))))
        files = sorted((args.report / "definition" / "pages").glob("*/visuals/*/visual.json"))
        if not files:
            raise ValueError("không tìm thấy visual nào; cần thư mục .Report ở định dạng PBIR")
        total = 0
        for path in files:
            page = json.loads((path.parents[2] / "page.json").read_text(encoding="utf-8-sig"))
            text = path.read_bytes().decode("utf-8-sig")
            container = json.loads(text)
            visual = container.get("visual", {})
            if visual.get("visualType") not in TABLES or page.get("visibility") == "HiddenInViewMode":
                continue
            changed = change(visual)
            if not changed:
                continue
            total += 1
            names = {p["queryRef"]: p.get("displayName") or p.get("nativeQueryRef") or p["queryRef"]
                     for p in values_of(visual)}
            print(f"  {page['displayName']} / {path.parent.name}: "
                  + ", ".join(name for ref, name in names.items() if ref in changed))
            if args.apply:
                new = json.dumps(container, indent=2, ensure_ascii=False)
                path.write_bytes((new.replace("\n", "\r\n") if "\r\n" in text else new).encode("utf-8"))
    except (OSError, ConfigError, ValueError, KeyError) as error:
        print(f"Không xử lý được báo cáo: {error}", file=sys.stderr)
        return 2
    if not total:
        print(f"Các bảng đều đúng quy tắc {rule}.")
        return 0
    if not args.apply:
        print(f"{total} bảng chưa đúng quy tắc {rule}. Thêm --apply để ghi.")
        return 1
    print(f"Đã ghi {total} bảng.")
    if config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


def main() -> int:
    def prepare(config: ProjectConfig, model: Model) -> Change:
        return lambda visual: pair_columns(visual, model, config["companionColumnWidth"])

    return run(__doc__, "L7", prepare)


if __name__ == "__main__":
    sys.exit(main())
