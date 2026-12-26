"""Keep a clear gap between the header (title, filters, navigation) and the first chart or card of every page (rule L8).

Everything below the header moves by the same distance, and the page height with it, so the layout stays the same.
The "data updated" line may lie in the gap: the distance counts from the filters.

Usage: python harness/scripts/header_gap.py <Name.Report> [--apply] [--page <page>]
Without --apply it only lists the changes. Setting in harness.json: headerGap.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any, Collection, Dict, List, Optional, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_bridge import apply_changes  # noqa: E402
from project_config import ConfigError, load_config  # noqa: E402
from sync_layout import BACKGROUND_TYPES, FILTER_TYPES, MIN_PAGE_WIDTH, Item  # noqa: E402

HEADER_TYPES = FILTER_TYPES | BACKGROUND_TYPES | {"pageNavigator", "bookmarkNavigator"}
Box = Tuple[str, float, float]  # visual type, top, bottom


def header_and_body(boxes: List[Box]) -> Optional[Tuple[float, float]]:
    """Bottom of the header and top of the content; None when the page has no header above its content."""
    top = min((y for kind, y, _ in boxes if kind not in HEADER_TYPES), default=None)
    if top is None:
        return None
    bottom = max((end for kind, _, end in boxes if kind in HEADER_TYPES and end <= top + 1), default=None)
    return None if bottom is None else (bottom, top)


def spread(page: Dict[str, Any], items: List[Item], gap: float, update_measures: Collection[str]) -> float:
    """Move the content so that it starts `gap` below the header. Returns the distance moved."""
    placed = [i for i in items if "parentGroupName" not in i.data and not i.data.get("isHidden")]
    lines = [i for i in placed if len(i.fields) == 1 and i.fields[0] in update_measures]
    found = header_and_body([(i.type, i.position["y"], i.position["y"] + i.position["height"])
                             for i in placed if i not in lines])
    if found is None:
        return 0
    bottom, top = found
    shift = bottom + gap - top
    if abs(shift) < 1:
        return 0
    for item in items:
        if "parentGroupName" not in item.data and item not in lines and item.position["y"] >= top - 1:
            item.position["y"] += shift
    page["height"] += shift
    return shift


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
            shift = spread(page, items, config["headerGap"], config.update_measures())
            if not shift:
                continue
            changed += 1
            print(f"  {page['displayName']}: dời phần nội dung {shift:+g} px, trang cao {page['height']:g} px")
            if args.apply:
                for target, data in [(path, page)] + [(i.path, i.data) for i in items if i.data != i.original]:
                    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    except (OSError, ConfigError, ValueError, KeyError) as error:
        print(f"Không chỉnh được khoảng cách: {error}", file=sys.stderr)
        return 2
    print(f"{'Đã ghi' if args.apply else 'Mới xem trước, chưa ghi:'} {changed} trang.")
    if args.apply and changed and config["autoReload"]:
        print(apply_changes(args.report)[1])
    return 0


if __name__ == "__main__":
    sys.exit(main())
