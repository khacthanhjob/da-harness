"""Add this harness to another project, or update the copy it already has.

Usage: python harness/init_project.py <project folder> [--report-name "<report>"]

`harness/` in the project is created or refreshed. The project's own files
(harness.json, CLAUDE.md, other MCP servers in .mcp.json) are never overwritten,
and nothing is deleted.
"""
from __future__ import annotations

import argparse
import json
import shutil
import sys
from pathlib import Path

HARNESS_DIR = Path(__file__).resolve().parent
TEMPLATES = HARNESS_DIR / "templates"


def merge_mcp(path: Path) -> str:
    """Register the Power BI server, keeping whatever is already configured."""
    ours = json.loads((TEMPLATES / "mcp.json").read_text(encoding="utf-8"))["mcpServers"]
    current = json.loads(path.read_text(encoding="utf-8-sig")) if path.exists() else {}
    servers = current.setdefault("mcpServers", {})
    missing = {name: server for name, server in ours.items() if name not in servers}
    if not missing:
        return "kept"
    servers.update(missing)
    existed = path.exists()
    path.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return "updated" if existed else "created"


def install(target: Path, report_name: str = "") -> dict[str, str]:
    target = target.resolve()
    destination = target / "harness"
    if destination == HARNESS_DIR or HARNESS_DIR in (target, *target.parents):
        raise ValueError(f"{target} already contains this harness; choose another project folder.")
    if destination.exists() and not (destination / "init_project.py").is_file():
        raise ValueError(f"{destination} exists but is not a copy of this harness; rename it first.")
    target.mkdir(parents=True, exist_ok=True)

    # First, so that an invalid .mcp.json stops the run before anything is copied.
    results = {".mcp.json": merge_mcp(target / ".mcp.json")}
    results["harness/"] = "updated" if destination.exists() else "created"
    shutil.copytree(
        HARNESS_DIR,
        destination,
        dirs_exist_ok=True,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "node_modules"),
    )

    config = target / "harness.json"
    results["harness.json"] = "kept" if config.exists() else "created"
    if not config.exists():
        settings = {
            "reportName": report_name,
            "measureTable": None,
            "maxDateMeasure": None,
            "language": None,
            "theme": None,
            "designRules": None,
            "periods": [],
            "cardPeriods": [],
            "lowerIsBetter": [],
            "factTables": [],
            "dynamicMeasureTables": [],
            "helperMeasures": [],
        }
        config.write_text(json.dumps(settings, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    guide = target / "CLAUDE.md"
    results["CLAUDE.md"] = "kept" if guide.exists() else "created"
    if not guide.exists():
        shutil.copyfile(TEMPLATES / "CLAUDE.md", guide)

    (target / "source").mkdir(exist_ok=True)
    return results


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Add the Power BI harness to a project, or update it.")
    parser.add_argument("project", type=Path)
    parser.add_argument("--report-name", default="", help="Part of the Power BI Desktop window title.")
    args = parser.parse_args()
    try:
        results = install(args.project, args.report_name)
    except (OSError, ValueError) as error:
        print(f"Error: {error}", file=sys.stderr)
        return 1
    for name, action in results.items():
        print(f"{action:<8} {name}")
    if results["CLAUDE.md"] == "kept":
        print("\nCLAUDE.md was kept: add the rules from harness/templates/CLAUDE.md to it yourself.")
    print(f"\nNext: put the .pbix in {args.project / 'source'} and review {args.project / 'harness.json'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
