"""Write a measure dictionary (Markdown): meaning, where it is used, what it depends on, DAX.

Usage: python harness/scripts/document_measures.py <model> [--report <Name.Report>] [--output <file.md>]
A model is a .pbix or a semantic_model.json.
"""
from __future__ import annotations

import argparse
import sys
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_model import dependencies, unused_measures  # noqa: E402
from project_config import ConfigError, load_config  # noqa: E402
from read_pbix import load_model  # noqa: E402
from report_refs import ReportRefs, load_refs  # noqa: E402


def render(model: Dict[str, Any], report: Optional[ReportRefs], title: str) -> str:
    measures = sorted(model["measures"], key=lambda m: (m["tableName"], m.get("displayFolder") or "", m["name"]))
    by_measure, _ = dependencies(model)
    unused = set(unused_measures(model, report)) if report else set()
    missing = sum(not m.get("description") for m in measures)
    lines: List[str] = [
        f"# Từ điển measure: {title}",
        "",
        f"{len(measures)} measure, {missing} chưa có mô tả."
        + (f" {len(unused)} có vẻ không dùng." if report else ""),
        "",
        "File này được sinh tự động. Muốn sửa mô tả, sửa thuộc tính Description của measure trong Power BI rồi chạy lại.",
    ]
    table = None
    for m in measures:
        if m["tableName"] != table:
            table = m["tableName"]
            lines += ["", f"## {table}"]
        lines += ["", f"### {m['name']}", "", m.get("description") or "_Chưa có mô tả._", ""]
        if m.get("displayFolder"):
            lines.append(f"- Thư mục: {m['displayFolder']}")
        if m.get("formatStringExpression"):
            lines.append("- Định dạng: động, tính bằng DAX")
        elif m.get("formatString"):
            lines.append(f"- Định dạng: `{m['formatString']}`")
        if report:
            places = sorted(report.places.get(m["name"], ()))
            where = "; ".join(places) or ("có vẻ không dùng" if m["name"] in unused else "gián tiếp")
            lines.append(f"- Dùng ở: {where}")
        if by_measure[m["name"]]:
            lines.append("- Dựa trên: " + ", ".join(sorted(by_measure[m["name"]])))
        lines += ["", "```dax", (m.get("expression") or "").strip(), "```"]
    return "\n".join(lines) + "\n"


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Write a measure dictionary in Markdown.")
    parser.add_argument("model", type=Path, help=".pbix or semantic_model.json")
    parser.add_argument("--report", type=Path, help="A .Report folder or .pbix; a .pbix model uses its own report.")
    parser.add_argument("--output", type=Path, help="Default: <outputDir>/measure_dictionary_<model>.md")
    args = parser.parse_args()
    try:
        config = load_config()
        model = load_model(args.model)
        report_path = args.report or (args.model if args.model.suffix.lower() == ".pbix" else None)
        report = load_refs(report_path) if report_path else None
    except (OSError, ConfigError, ValueError, KeyError, zipfile.BadZipFile) as error:
        print(f"Không đọc được {args.model}: {error}", file=sys.stderr)
        return 2
    title = model.get("targetName") or args.model.stem
    output = args.output or config.output_dir / f"measure_dictionary_{title.replace(' ', '_')}.md"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(render(model, report, title), encoding="utf-8")
    print(f"Đã ghi {len(model['measures'])} measure vào {output}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
