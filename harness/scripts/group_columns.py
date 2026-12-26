"""Give the columns of tables and matrices one color per group of measures, and keep each group together.

Usage: python harness/scripts/group_columns.py <Name.Report> [--model output/semantic_model.json] [--apply]

The groups come from `measureGroups` in harness.json:
  [{"name": "...", "colors": ["<lightest>", "<darkest>"], "measures": ["<measure>", ...]}, ...]
Groups stand in the order in which they first appear in the table, and measures keep their order inside a
group. A companion column (see pair_columns.py) follows its measure and shares its color. Cells without a value
get no color. Measures of no group keep their color and stand last; colors set by a rule or a measure are kept.
A table where no measure has a group is left alone.
Without --apply it only lists the columns. Exit codes are those of pair_columns.py.
"""
from __future__ import annotations

import sys
from pathlib import Path
from typing import Any, Dict, List, Optional, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))
from pair_columns import Change, Model, column_pairs, run, values_of  # noqa: E402
from project_config import ConfigError, ProjectConfig  # noqa: E402

EVERY_ROW = [{"dataViewWildcard": {"matchingOption": 1}}]


def read_groups(config: ProjectConfig) -> Dict[str, Dict[str, Any]]:
    """measure -> its group"""
    groups: Dict[str, Dict[str, Any]] = {}
    for group in config["measureGroups"]:
        if len(group["colors"]) != 2:
            raise ConfigError(f"measureGroups: nhóm {group['name']} cần đúng hai màu, nhạt rồi đậm")
        for name in group["measures"]:
            if name in groups:
                raise ConfigError(f"measureGroups: {name} nằm ở hai nhóm")
            groups[name] = group
    if not groups:
        raise ConfigError("chưa khai báo measureGroups trong harness.json")
    return groups


def scale(field: Dict[str, Any], colors: List[str]) -> Dict[str, Any]:
    low, high = ({"color": {"Literal": {"Value": f"'{color}'"}}} for color in colors)
    return {"solid": {"color": {"expr": {"FillRule": {"Input": field, "FillRule": {"linearGradient2": {
        "min": low, "max": high, "nullColoringStrategy": {"strategy": {"Literal": {"Value": "'noColor'"}}}}}}}}}}


def set_color(visual: Dict[str, Any], projection: Dict[str, Any], colors: List[str]) -> bool:
    items = visual.setdefault("objects", {}).setdefault("values", [])
    selector = {"data": EVERY_ROW, "metadata": projection["queryRef"]}
    entry = next((i for i in items if i.get("selector") == selector), None)
    current = entry["properties"].get("backColor") if entry else None
    if current is not None:
        rule = current.get("solid", {}).get("color", {}).get("expr", {}).get("FillRule", {}).get("FillRule", {})
        if "linearGradient2" not in rule:
            return False  # has a meaning of its own
    wanted = scale(projection["field"], colors)
    if current == wanted:
        return False
    if entry is None:
        entry = {"properties": {}, "selector": selector}
        items.append(entry)
    entry["properties"]["backColor"] = wanted
    return True


def group_columns(visual: Dict[str, Any], model: Model, groups: Dict[str, Dict[str, Any]]) -> Set[str]:
    """Order and color the measures of a table; returns the columns that changed."""
    projections = values_of(visual)
    leader = {companion: main for main, found in column_pairs(visual, model) for companion in found}
    names = {p["queryRef"]: p.get("field", {}).get("Measure", {}).get("Property") for p in projections}

    def group_of(projection: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        ref = projection["queryRef"]
        return groups.get(names.get(leader.get(ref, ref)) or "")

    order: List[str] = []
    for projection in projections:
        group = group_of(projection)
        if group and group["name"] not in order:
            order.append(group["name"])
    if not order:
        return set()

    def place(projection: Dict[str, Any]) -> int:
        group = group_of(projection)
        if group:
            return order.index(group["name"])
        # Text columns of a table stay in front.
        return len(order) if names[projection["queryRef"]] or projection["queryRef"] in leader else -1

    ordered = sorted(projections, key=place)
    changed = {new["queryRef"] for old, new in zip(projections, ordered) if old is not new}
    projections[:] = ordered
    for projection in projections:
        group = group_of(projection)
        if group and set_color(visual, projection, group["colors"]):
            changed.add(projection["queryRef"])
    return changed


def main() -> int:
    def prepare(config: ProjectConfig, model: Model) -> Change:
        groups = read_groups(config)
        return lambda visual: group_columns(visual, model, groups)

    return run(__doc__, "L8", prepare)


if __name__ == "__main__":
    sys.exit(main())
