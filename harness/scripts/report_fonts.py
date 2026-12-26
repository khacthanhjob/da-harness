"""Fonts and sizes that a visual really shows: its own settings, then the custom theme, then the base theme.

Sizes that neither names stay unknown (None): Power BI picks them itself.
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from typing import Any, Callable, Dict, Iterable, List, NamedTuple, Optional, Set

sys.path.insert(0, str(Path(__file__).resolve().parent))
from sync_layout import TITLE_ROLES, text_parts  # noqa: E402

SIZE_PROPS = {"fontSize", "textSize"}  # themes use either name
# Off unless something turns them on.
HIDDEN_BY_DEFAULT = {"labels", "subTitle", "categoryLabels", "referenceLabelDetail"}


class Text(NamedTuple):
    role: str
    size: Optional[float]  # None = not set anywhere we can see
    font: Optional[str]


def font_name(value: str) -> str:
    """"'Segoe UI Semibold', helvetica, sans-serif" -> "Segoe UI"."""
    first = value.split(",")[0].strip().strip("'\"").strip()
    return re.sub(r"\s+(Semibold|Semilight|Light|Bold)$", "", first, flags=re.IGNORECASE)


def literal_value(value: Any) -> Any:
    """A literal of a visual, or a plain value of a theme; None for anything calculated."""
    if isinstance(value, dict):
        value = value.get("expr", {}).get("Literal", {}).get("Value")
        if value in ("true", "false"):
            return value == "true"
        if isinstance(value, str) and re.fullmatch(r"-?[\d.]+[DLM]?", value):
            return float(value.rstrip("DLM"))
        return value[1:-1].replace("''", "'") if isinstance(value, str) and value.startswith("'") else None
    return value


def load_themes(collection: Dict[str, Any], names: Iterable[str], read: Callable[[str], bytes]) -> List[Dict[str, Any]]:
    """The custom and the base theme of a report, in that order; one that is not in the file is left out."""
    files = {Path(name).name.casefold(): name for name in names if "StaticResources" in name}
    themes = []
    for key in ("customTheme", "baseTheme"):
        name = collection.get(key, {}).get("name", "").casefold()
        path = files.get(name) or files.get(name + ".json")
        if name and path:
            themes.append(json.loads(read(path).decode("utf-8-sig")))
    return themes


def theme_value(themes: List[Dict[str, Any]], kind: str, name: str, prop: str) -> Any:
    props = SIZE_PROPS if prop in SIZE_PROPS else {prop}
    for theme in themes:
        for visual_type in (kind, "*"):
            for item in theme.get("visualStyles", {}).get(visual_type, {}).get("*", {}).get(name, []):
                for key in props & set(item):
                    return item[key]
    return None


def panel_radius(themes: List[Dict[str, Any]]) -> Any:
    """How round the theme makes the frame of a chart or table."""
    return next((r for r in (theme_value(themes, kind, "border", "radius") for kind in ("tableEx", "lineChart"))
                 if r is not None), None)


def report_themes(report: Path) -> List[Dict[str, Any]]:
    """The themes of a .Report folder."""
    file = report / "definition" / "report.json"
    collection = json.loads(file.read_text(encoding="utf-8-sig")).get("themeCollection", {}) if file.is_file() else {}
    return load_themes(collection, [str(p) for p in report.glob("StaticResources/**/*.json")],
                       lambda name: Path(name).read_bytes())


def theme_font(themes: List[Dict[str, Any]], role: str) -> Optional[str]:
    text_class = "title" if role in TITLE_ROLES else "label"
    return next((t["textClasses"][text_class]["fontFace"] for t in themes
                 if t.get("textClasses", {}).get(text_class, {}).get("fontFace")), None)


def visual_texts(
    kind: str, objects: Dict[str, Any], containers: Dict[str, Any], themes: List[Dict[str, Any]]
) -> Set[Text]:
    found = set()
    for role, where, name, size_prop, font_prop in text_parts(kind):
        items = (objects if where == "objects" else containers).get(name, [])
        base: Dict[str, Any] = {}
        for item in items:
            if item.get("selector") in (None, {"id": "default"}):
                base.update(item.get("properties", {}))

        def value(prop: str) -> Any:
            own = literal_value(base.get(prop))
            return own if own is not None else theme_value(themes, kind, name, prop)

        def text(size: Any, font: Any) -> Text:
            font = font or theme_font(themes, role)
            return Text(role, float(size) if isinstance(size, (int, float)) else None, font_name(font) if font else None)

        show = value("show")
        if show is False or (show is None and name in HIDDEN_BY_DEFAULT):
            continue
        size, font = value(size_prop), value(font_prop)
        if name.startswith("referenceLabel") and name not in objects:
            continue  # a card without rows
        found.add(text(size, font))
        # Parts with a setting of their own, such as one series.
        for item in items:
            props = item.get("properties", {})
            if item.get("selector") not in (None, {"id": "default"}) and {size_prop, font_prop} & set(props):
                found.add(text(literal_value(props.get(size_prop)) or size, literal_value(props.get(font_prop)) or font))
    return {text for text in found if text.size or text.font}
