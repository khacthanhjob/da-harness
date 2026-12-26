"""Per-project settings, read from `harness.json`.

Everything specific to one report belongs there, so the harness itself can be
copied to other projects unchanged. The file is looked up from the current
directory upwards; its folder is the project root that relative paths refer to.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

CONFIG_NAME = "harness.json"
HARNESS_DIR = Path(__file__).resolve().parent.parent

DEFAULTS: Dict[str, Any] = {
    # Part of the Power BI Desktop window title or model name.
    "reportName": "",
    "outputDir": "output",
    # null = the templates shipped with the harness.
    "measureTemplates": None,
    # Host table for brand-new origin measures.
    "measureTable": None,
    # Host table for Label measures; null = same table as the origin measure.
    "labelTable": None,
    # DAX reference such as 'Date'[Date]; null = detect it from the model.
    "dateColumn": None,
    # Measure returning the last date with data; needed by --yoy-mode maxdate.
    "maxDateMeasure": None,
    # Language of generated card titles, and of chart titles: a key of `titleTemplates`, such as "vi" or "en".
    "language": None,
    # Design choices of the project, as paths; null = none. See design/DESIGN_RULES.md.
    "theme": None,
    "themeOverrides": None,
    "designRules": None,
    # Limits of check_report_design.py.
    "maxChartsPerPage": 8,
    "minTitleWords": 4,
    # Page layout, in px. The page height is free: it follows the content.
    "pageWidth": 1920,
    "visualGap": 16,
    # Between the header (title, filters) and the first chart or card. See header_gap.py.
    "headerGap": 32,
    # Width of a table column that adds meaning to the measure before it. See pair_columns.py.
    "companionColumnWidth": 64,
    # After a script writes a report, show the change in the open Power BI Desktop. See desktop_bridge.py.
    "autoReload": True,
    # Press "Refresh now" after every model reload. Off: refresh only when new data or new calculated values are needed,
    # with `desktop_bridge.py refresh`. The button text follows Desktop's language.
    "autoRefresh": False,
    "refreshButton": "Refresh now",
    "style": "modern",
    # Comparison periods are the project's choice; nothing is created for a period that is not listed.
    "periods": [],
    "yoyMode": "standard",
    # KPI cards: periods to compare with, and colors of the change label.
    "cardPeriods": [],
    "cardColors": {"good": "#1E7B34", "bad": "#C62828", "neutral": "#605E5C"},
    # Measures where an increase is bad.
    "lowerIsBetter": [],
    # Page header in two rows, in px. See header_rows.py.
    "header": {
        # Side margin, top of the first row, its height, the space to the filters below it and their height.
        "x": 24, "y": 12, "height": 52, "rowGap": 12, "filterHeight": 64,
        # Sets of buttons are taller: their name stands above them.
        "buttonHeight": 92,
        # null = a click filters by the clicked button. A text such as "All" adds a button with that text in front of every
        # set: all buttons look selected while nothing is filtered, and a click then takes the clicked button out.
        "selectAllButton": None,
        # Empty space that Power BI keeps left and right of the box of a dropdown and of the two boxes of a date range.
        # Filters are placed by their boxes, so that these line up with the cards below and with one another.
        "filterInset": {"dropdown": [6, 6], "date": [8, 16]},
        # Width of one page in the page navigation.
        "navigationTabWidth": 140,
        # {"path", "width", "height"}; null = the logo another page has, if any.
        "logo": None,
        # Moves the logo when the picture has empty margins, so that the drawing itself lines up with the page.
        "logoOffset": {"x": 0, "y": 0},
        # "Table.Measure" texts with the date of the latest data that a page may already show.
        "updateMeasures": [],
        # [{"field": "Table.Column", "label": "..."}]: filters that belong on every page.
        "filters": [],
        "filterWidth": 168,
    },
    # "Data updated" line below the header of every page. See update_line.py for `lines`.
    "updateLine": {"corner": "left", "y": None, "width": 320, "height": 20, "lines": []},
    # In pt; null = leave as it is.
    "fontSizes": {
        "pageTitle": 24, "updateText": 10, "filterLabel": 13, "filterValue": 12, "chartTitle": 12,
        "chartSubtitle": 11, "chartText": 11, "tableText": 11, "cardLabel": 12, "cardText": 11, "cardValue": None,
    },
    # Empty space inside charts and tables, in px; barGap is the gap between bars in %. null = leave as it is.
    "chartSpace": {"top": 8, "side": 12, "bottom": 8, "titleGap": 4, "plotGap": 6, "barGap": 25},
    # Rounded corners in px: panels are charts, tables and cards; controls are buttons and page navigation; inputs are
    # dropdowns. "theme" = as the theme rounds its charts; "auto" = less than the panels, by size. null = leave as it is.
    "cornerRadius": {"panel": "theme", "control": "auto", "input": "auto"},
    # Subtitles under chart titles: the title alone must say what the chart shows.
    "chartSubtitles": False,
    # Same small margins and gaps in every card.
    "compactCards": True,
    # null = the theme's fonts. titleFontFamily is for titles and labels (TITLE_ROLES in
    # sync_layout.py); null = the same as fontFamily.
    "fontFamily": None,
    "titleFontFamily": None,
    # Classification hints where formulas are not enough.
    # {"<measure>": "<role>"}, with a role of build_measure_graph.MEASURE_ROLES.
    "measureRoles": {},
    "factTables": [],
    "dynamicMeasureTables": [],
    "helperMeasures": [],
}


class ConfigError(ValueError):
    pass


class ProjectConfig:
    def __init__(self, values: Optional[Dict[str, Any]] = None, root: Optional[Path] = None) -> None:
        values = values or {}
        unknown = sorted(set(values) - set(DEFAULTS))
        if unknown:
            raise ConfigError(f"Unknown setting(s) in {CONFIG_NAME}: {', '.join(unknown)}")
        self.root = root or Path.cwd()
        self._values = {**DEFAULTS, **values}

    def __getitem__(self, key: str) -> Any:
        return self._values[key]

    @property
    def output_dir(self) -> Path:
        return self.root / self["outputDir"]

    @property
    def templates_path(self) -> Path:
        custom = self["measureTemplates"]
        return self.root / custom if custom else HARNESS_DIR / "config" / "measure_templates.json"

    def update_measures(self) -> set[str]:
        """"Table.Measure" of every card that shows up to which day the data goes."""
        return {*({**DEFAULTS["header"], **self["header"]}["updateMeasures"]),
                *(line["measure"] for line in {**DEFAULTS["updateLine"], **self["updateLine"]}["lines"])}

    def names(self, key: str) -> set[str]:
        """A list setting as lower-case names."""
        return {name.lower() for name in self[key]}


def load_config(start: Optional[Path] = None) -> ProjectConfig:
    start = (start or Path.cwd()).resolve()
    for folder in (start, *start.parents):
        path = folder / CONFIG_NAME
        if path.is_file():
            try:
                return ProjectConfig(json.loads(path.read_text(encoding="utf-8-sig")), folder)
            except json.JSONDecodeError as error:
                raise ConfigError(f"Invalid JSON in {path}: {error}") from error
    return ProjectConfig(root=start)
