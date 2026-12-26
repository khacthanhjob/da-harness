"""Find which measures the pages of a report refer to (.pbix or PBIR .Report folder)."""
from __future__ import annotations

import json
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional, Set


@dataclass
class CardRow:
    """A reference label under the main measure of a card, with a label that compares the two."""
    place: str
    main: str
    value: str
    label: str
    colors: Set[str]
    # `value` is the measure of the title, which has both the period and the compared value in its text.
    in_title: bool = False


@dataclass
class ReportRefs:
    # measure -> places that use it, e.g. "Tổng quan / lineChart"
    places: Dict[str, Set[str]] = field(default_factory=dict)
    # Also kept by bookmarks, whose saved state may be out of date.
    bookmarks: Set[str] = field(default_factory=set)
    # Measures defined in the report itself.
    own_measures: Set[str] = field(default_factory=set)
    card_rows: List[CardRow] = field(default_factory=list)

    def add(self, names: Iterator[str], place: str) -> None:
        for name in names:
            self.places.setdefault(name, set()).add(place)


def measure_names(node: Any) -> Iterator[str]:
    """Yield measure references, also inside JSON stored as text (legacy layout)."""
    if isinstance(node, dict):
        measure = node.get("Measure")
        if isinstance(measure, dict) and isinstance(measure.get("Property"), str):
            yield measure["Property"]
        for value in node.values():
            yield from measure_names(value)
    elif isinstance(node, list):
        for value in node:
            yield from measure_names(value)
    elif isinstance(node, str) and node[:1] in ("{", "["):
        try:
            parsed = json.loads(node)
        except ValueError:
            return
        yield from measure_names(parsed)


def card_rows(visual: Dict[str, Any], place: str) -> Iterator[CardRow]:
    """Rows shown on a card. Settings of removed main measures and rows stay in the file: they are left out."""
    if visual.get("visualType") != "cardVisual":
        return
    if "projections" in visual:  # legacy layout
        selected = {s["Name"]: s for s in visual.get("prototypeQuery", {}).get("Select", [])}
        shown = {p["queryRef"]: selected.get(p["queryRef"], {}) for p in visual["projections"].get("Data", [])}
    else:
        data = visual.get("query", {}).get("queryState", {}).get("Data", {})
        shown = {p["queryRef"]: p["field"] for p in data.get("projections", [])}
    mains = {ref: name for ref, item in shown.items() for name in measure_names(item)}
    objects = visual.get("objects", {})

    def properties(kind: str) -> Dict[Any, Dict[str, Any]]:
        merged: Dict[Any, Dict[str, Any]] = {}
        for item in objects.get(kind, []):
            selector = item.get("selector") or {}
            merged.setdefault((selector.get("metadata"), selector.get("id")), {}).update(item.get("properties", {}))
        return merged

    def one(node: Any) -> Optional[str]:
        return next(measure_names(node), None)

    details, titles, values = (properties(f"referenceLabel{kind}") for kind in ("Detail", "Title", "Value"))
    for key, row in properties("referenceLabel").items():
        detail = details.get(key, {})
        hidden = detail.get("show", {}).get("expr", {}).get("Literal", {}).get("Value") == "false"
        value, label = one(row.get("value")), one(detail.get("detailValue"))
        if key[0] not in mains or not value:
            continue
        title = one(titles.get(key, {}).get("titleText"))
        if label and not hidden:
            yield CardRow(place, mains[key[0]], value, label, set(measure_names(detail.get("detailFontColor"))))
        elif title:
            colors = set(measure_names(values.get(key, {}).get("valueFontColor")))
            yield CardRow(place, mains[key[0]], title, value, colors, in_title=True)


def extension_measures(extensions: List[Dict[str, Any]]) -> Set[str]:
    return {
        measure["name"]
        for extension in extensions
        for entity in extension.get("entities", [])
        for measure in entity.get("measures", [])
    }


def read_layout(path: Path) -> Dict[str, Any]:
    with zipfile.ZipFile(path) as archive:
        if "Report/Layout" not in archive.namelist():
            raise ValueError("file .pbix này dùng định dạng PBIR; hãy lưu thành .pbip rồi dùng thư mục .Report")
        return json.loads(archive.read("Report/Layout").decode("utf-16-le").lstrip("\ufeff"))


def from_pbix(path: Path) -> ReportRefs:
    layout = read_layout(path)
    config = json.loads(layout.get("config") or "{}")
    refs = ReportRefs(
        bookmarks=set(measure_names(config.get("bookmarks", []))),
        own_measures=extension_measures(config.get("modelExtensions", [])),
    )
    refs.add(measure_names(layout.get("filters")), "bộ lọc báo cáo")
    for section in layout["sections"]:
        page = section["displayName"]
        refs.add(measure_names(section.get("filters")), f"{page} / bộ lọc trang")
        for container in section["visualContainers"]:
            visual = json.loads(container["config"]).get("singleVisual", {})
            place = f"{page} / {visual.get('visualType', 'group')}"
            # Not `query` and `dataTransforms`: they are caches that can be out of date.
            refs.add(measure_names([container["config"], container.get("filters")]), place)
            refs.card_rows += card_rows(visual, page)
    return refs


def from_pbir(folder: Path) -> ReportRefs:
    def read(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8-sig")) if path.is_file() else {}

    definition = folder / "definition"
    if not (definition / "pages").is_dir():
        raise ValueError("không tìm thấy definition/pages; thư mục .Report phải ở định dạng PBIR")
    refs = ReportRefs(own_measures=extension_measures([read(definition / "reportExtensions.json")]))
    refs.add(measure_names(read(definition / "report.json")), "bộ lọc báo cáo")
    for page_file in sorted((definition / "pages").glob("*/page.json")):
        page = read(page_file)
        refs.add(measure_names(page), f"{page['displayName']} / bộ lọc trang")
        for visual_file in sorted(page_file.parent.glob("visuals/*/visual.json")):
            container = read(visual_file)
            kind = container.get("visual", {}).get("visualType", "group")
            refs.add(measure_names(container), f"{page['displayName']} / {kind}")
            refs.card_rows += card_rows(container.get("visual", {}), page["displayName"])
    for bookmark in (definition / "bookmarks").glob("*.bookmark.json"):
        refs.bookmarks.update(measure_names(read(bookmark)))
    return refs


def load_refs(path: Path) -> ReportRefs:
    return from_pbir(path) if path.is_dir() else from_pbix(path)
