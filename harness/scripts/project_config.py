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
    "style": "modern",
    "periods": ["PY", "PM", "PD", "YoY"],
    "yoyMode": "standard",
    # KPI cards: periods to compare with, and colors of the change label.
    "cardPeriods": ["PY", "YoY"],
    "cardColors": {"good": "#1E7B34", "bad": "#C62828", "neutral": "#605E5C"},
    # Measures where an increase is bad, such as cost.
    "lowerIsBetter": [],
    # Classification hints for names the graph builder cannot guess.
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
