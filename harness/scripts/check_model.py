"""Check semantic models and compare the measures they share (read-only).

Usage:
  python harness/scripts/check_model.py <model> [<model> ...] [--report <Name.Report>] [--all]

A model is a .pbix or a semantic_model.json. The report inside a .pbix is used
automatically; for a semantic_model.json name it with --report.
Exit code: 0 = no errors, 1 = errors found, 2 = a file cannot be read.
"""
from __future__ import annotations

import argparse
import re
import sys
import zipfile
from collections import defaultdict
from datetime import date
from itertools import combinations
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_measure_graph import parse_dax_references  # noqa: E402
from read_pbix import load_model  # noqa: E402
from report_refs import ReportRefs, load_refs  # noqa: E402

ERROR, WARN = "LỖI", "NHẮC"
SHOWN = 8

# (level, code, message, items)
Finding = Tuple[str, str, str, List[str]]

RE_TOKEN = re.compile(
    r"""(?P<text>"(?:[^"]|"")*")|(?P<name>'[^']*'|\[[^\]]*\])|(?P<comment>/\*.*?\*/|(?://|--)[^\r\n]*)""", re.DOTALL
)
# Names that say which kind of same period they are.
RE_KIND_IN_NAME = re.compile(r"YoY (?:Full|ToDate)\b", re.IGNORECASE)
# A date column compared with a last date, inside FILTER or as its own CALCULATE filter.
RE_CUT_YEAR = re.compile(r"\]\s*<=?")


def clean(expression: str, names: bool = True) -> str:
    """Drop comments and blank out text; optionally blank out 'table' and [name] too."""

    def replace(match: re.Match[str]) -> str:
        if match["comment"]:
            return " "
        if match["text"]:
            return '""'
        return match[0] if names else "x"

    return RE_TOKEN.sub(replace, expression or "")


def normalized(expression: str) -> str:
    """Formula without comments, spacing and letter case, but with its text literals."""
    without_comments = RE_TOKEN.sub(lambda m: " " if m["comment"] else m[0], expression or "")
    return re.sub(r"\s+", "", without_comments).casefold()


def dependencies(model: Dict[str, Any]) -> Tuple[Dict[str, Set[str]], Set[str]]:
    """Measures used by each measure, and measures used by calculated tables and columns."""
    known = {m["name"].lower(): m["name"] for m in model["measures"]}

    def refs(expression: str) -> Set[str]:
        return set(parse_dax_references(expression, known, {}, {})["measure_refs"])

    by_measure = {
        m["name"]: refs(f'{m.get("expression", "")}\n{m.get("formatStringExpression") or ""}') - {m["name"]}
        for m in model["measures"]
    }
    by_model: Set[str] = set()
    for column in model["columns"]:
        if column.get("isCalculated"):
            by_model |= refs(column.get("expression", ""))
    for table in model["tables"]:
        for partition in table.get("partitionDetails", []):
            if partition.get("sourceType") == "Calculated":
                by_model |= refs(partition.get("expression", ""))
    return by_measure, by_model


def unused_measures(model: Dict[str, Any], report: ReportRefs) -> List[str]:
    by_measure, used = dependencies(model)
    pending = [n for n in used | set(report.places) | report.bookmarks if n in by_measure]
    reached: Set[str] = set()
    while pending:
        name = pending.pop()
        if name not in reached:
            reached.add(name)
            pending.extend(by_measure[name])
    return sorted(set(by_measure) - reached)


def check_card_rows(model: Dict[str, Any], report: ReportRefs) -> List[Finding]:
    """Labels and colors that do not compare the two numbers on their row. See design/MEASURE_RULES.md."""
    by_measure, _ = dependencies(model)
    codes = {m["name"]: clean(m.get("expression", "")) for m in model["measures"]}
    texts = {m["name"] for m in model["measures"]
             if (m.get("formatString") or "Text") == "Text" and '"' in m.get("expression", "")
             and not m.get("formatStringExpression")}

    def same_number(name: str) -> str:
        """The measure behind one that only shows it in another format."""
        while re.fullmatch(r"\s*\[[^\]]+\]\s*", codes[name]) and len(by_measure[name]) == 1:
            name = next(iter(by_measure[name]))
        return name

    def by_function(name: str, main: str) -> bool:
        """Function([main]): what it compares with is inside the function; check_card_values.py checks the numbers."""
        return re.fullmatch(r"\s*\w+\s*\(\s*\[" + re.escape(main) + r"\]\s*\)\s*", codes[name], re.IGNORECASE) is not None

    def reach(name: str) -> Set[str]:
        found: Set[str] = set()
        pending = list(by_measure[name])
        while pending:
            item = pending.pop()
            if item not in found:
                found.add(item)
                pending.extend(by_measure[item])
        return found

    labels: Dict[str, None] = {}
    colors: Dict[str, None] = {}
    percents: Dict[str, None] = {}
    foreign: Dict[str, None] = {}
    circular: Dict[str, None] = {}
    mains = {row.main for row in report.card_rows}
    for row in report.card_rows:
        if not {row.main, row.value, row.label, *row.colors} <= set(by_measure):
            continue  # reported as M1
        value = row.value
        # A text shows the compared value: the label is calculated from the number behind it, not from the text.
        is_text = row.in_title or (value in texts and value not in reach(row.label))
        display = {row.label, *row.colors} | ({value} if is_text else set())
        used = sorted(display & reach(row.main))
        if used:
            circular[f"{row.place}: [{row.main}] dùng [{'], ['.join(used)}]"] = None
        if is_text:
            value = next((n for n in sorted(by_measure[value]) if row.main in reach(n)), None)
            if not value and row.main in by_measure[row.value]:
                value = row.main  # the text calculates the compared value itself
            if not value:
                # An ordinary title does not depend on any main measure: then the row compares nothing.
                others = sorted(reach(row.value) & (mains - {row.main}))
                if others:
                    foreign[f"{row.place}: [{row.main}], giá trị so sánh [{row.value}] lấy từ [{'], ['.join(others)}]"] = None
                elif not row.in_title:
                    labels[f"{row.place}: [{row.main}], giá trị so sánh [{row.value}] không tính từ chỉ số này"] = None
                continue
        where = f"{row.place}: [{row.main}] so với [{value}]"
        if not {row.main, value} <= reach(row.label):
            labels[f"{where}, nhãn [{row.label}]"] = None
            continue
        value = same_number(value)
        for color in sorted(row.colors):
            if color != value and by_function(color, row.main) and by_function(value, row.main):
                continue
            if not {row.main, value} <= reach(color):
                colors[f"{where}, màu [{color}]"] = None
        steps = {row.label, *by_measure[row.label]} - {row.main, value}
        divided = [n for n in steps if re.search(r"\bDIVIDE\s*\(", codes[n], re.IGNORECASE)]
        if divided and value != row.main and not any(value in by_measure[n] for n in divided):
            percents[f"{where}, nhãn [{row.label}]"] = None
    return [
        (WARN, code, message, list(items)) for code, message, items in (
            ("K1", "nhãn trên card không tính từ chỉ số chính và giá trị so sánh của dòng đó", labels),
            ("K2", "màu của nhãn không lấy từ chênh lệch giữa hai số trên dòng đó", colors),
            ("K3", "phần trăm thay đổi không chia cho giá trị so sánh", percents),
            ("K4", "giá trị so sánh trên dòng phụ thuộc về chỉ số khác", foreign),
            ("K5", "measure chính phụ thuộc ngược vào nhãn, màu hoặc chữ của dòng phụ", circular),
        ) if items
    ]


def unused_variables(code: str) -> List[str]:
    names = re.findall(r"\bVAR\s+(\w+)\s*=", code, re.IGNORECASE)
    return [n for n in names if len(re.findall(rf"\b{re.escape(n)}\b", code, re.IGNORECASE)) == 1]


def check_model(model: Dict[str, Any], report: Optional[ReportRefs], today: date) -> List[Finding]:
    measures = {m["name"]: m.get("expression", "") for m in model["measures"]}
    codes = {name: clean(expression) for name, expression in measures.items()}
    found: List[Finding] = []

    def add(level: str, code: str, message: str, items: List[str]) -> None:
        if items:
            found.append((level, code, message, items))

    if report:
        add(ERROR, "M1", "báo cáo trỏ tới measure không còn trong model", [
            f"{name} ({', '.join(sorted(places))})"
            for name, places in sorted(report.places.items())
            if name not in measures and name not in report.own_measures
        ])

    same: Dict[str, List[str]] = defaultdict(list)
    for name, expression in measures.items():
        if normalized(expression):
            same[normalized(expression)].append(name)
    add(WARN, "M2", "các measure có công thức giống hệt nhau", [" = ".join(g) for g in same.values() if len(g) > 1])

    # Dividing by a non-zero number is safe.
    division = re.compile(r"/(?!\s*(?:[1-9]|0?\.\d))")
    add(WARN, "M3", 'dùng dấu "/" thay vì DIVIDE, có thể lỗi khi chia cho 0',
        [n for n, e in measures.items() if division.search(clean(e, names=False))])

    dead = {n: unused_variables(c) for n, c in codes.items()}
    add(WARN, "M4", "khai báo VAR nhưng không dùng, công thức có thể thiếu điều kiện",
        [f"{n} ({', '.join(v)})" for n, v in dead.items() if v])
    add(WARN, "M5", "lùi 365 ngày để lấy cùng kỳ: sai khi có năm nhuận, nên dùng EDATE(ngày, -12)",
        [n for n, c in codes.items() if re.search(r"-\s*365\b", c) and not dead[n]])

    yearly = [
        n for n, c in codes.items()
        if re.search(r"SAMEPERIODLASTYEAR", c, re.IGNORECASE) and not RE_KIND_IN_NAME.search(n)
    ]
    cut = [n for n in yearly if RE_CUT_YEAR.search(codes[n])]
    if cut and len(cut) < len(yearly):
        add(WARN, "M6", "cùng kỳ tính theo hai cách mà tên không phân biệt (nên tách thành YoY Full và YoY ToDate)", [
            "cắt đến ngày tương ứng: " + ", ".join(cut),
            "không cắt: " + ", ".join(n for n in yearly if n not in cut),
        ])

    if report:
        found += check_card_rows(model, report)
        add(WARN, "M7", "measure có vẻ không dùng (rà lại trước khi xoá)", unused_measures(model, report))
    add(WARN, "M8", "measure chưa có mô tả", [m["name"] for m in model["measures"] if not m.get("description")])
    add(WARN, "M9", "bảng ngày ẩn do Auto date/time sinh ra, nên tắt và dùng một bảng Date chung", [
        t["name"] for t in model["tables"] if t["name"].startswith(("LocalDateTable_", "DateTableTemplate_"))
    ])
    add(WARN, "M10", "quan hệ hai chiều hoặc nhiều-nhiều, dễ làm sai tổng", [
        f"{r['fromTable']}[{r['fromColumn']}] - {r['toTable']}[{r['toColumn']}]"
        for r in model["relationships"]
        if r["crossFilteringBehavior"] == "BothDirections" or r["fromCardinality"] == r["toCardinality"] == "Many"
    ])

    ended = []
    for table in model["tables"]:
        if table.get("dataCategory") != "Time" and table["name"].lower() != "date":
            continue
        for partition in table.get("partitionDetails", []):
            ends = [date(int(y), int(m), int(d)) for y, m, d in
                    re.findall(r"#date\((\d{4}),\s*(\d+),\s*(\d+)\)", partition.get("expression", ""))]
            if len(ends) > 1 and max(ends) < today:
                ended.append(f"{table['name']}: kết thúc {max(ends):%d/%m/%Y}")
    add(ERROR, "M11", "bảng ngày cố định đã hết hạn, dữ liệu sau ngày này không khớp được ngày", ended)
    return sorted(found, key=lambda f: f[0] != ERROR)


def compare_models(a: Dict[str, Any], b: Dict[str, Any]) -> Tuple[int, List[str]]:
    """Number of measures in both models, and those whose formulas differ."""
    first = {m["name"]: m.get("expression", "") for m in a["measures"]}
    second = {m["name"]: m.get("expression", "") for m in b["measures"]}
    shared = sorted(set(first) & set(second))
    return len(shared), [n for n in shared if normalized(first[n]) != normalized(second[n])]


def print_finding(finding: Finding, show_all: bool) -> None:
    level, code, message, items = finding
    print(f"  {level:<4} {code:<3} {message} ({len(items)})")
    for item in items if show_all else items[:SHOWN]:
        print(f"           - {item}")
    if not show_all and len(items) > SHOWN:
        print(f"           ... và {len(items) - SHOWN} mục nữa (thêm --all để xem hết)")


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description="Check semantic models and compare shared measures.")
    parser.add_argument("models", nargs="+", type=Path, help=".pbix or semantic_model.json")
    parser.add_argument("--report", type=Path, help="Report of the first model: a .Report folder or a .pbix.")
    parser.add_argument("--all", action="store_true", help="List every item.")
    args = parser.parse_args()

    models: List[Tuple[str, Dict[str, Any]]] = []
    errors = 0
    for index, path in enumerate(args.models):
        try:
            model = load_model(path)
            report_path = args.report if args.report and index == 0 else path if path.suffix.lower() == ".pbix" else None
            report = load_refs(report_path) if report_path else None
        except (OSError, ValueError, KeyError, zipfile.BadZipFile) as error:
            print(f"Không đọc được {path}: {error}", file=sys.stderr)
            return 2
        models.append((path.name, model))
        findings = check_model(model, report, date.today())
        errors += sum(1 for f in findings if f[0] == ERROR)
        print(f"\n[{path.name}] {len(model['tables'])} bảng, {len(model['measures'])} measure")
        for finding in findings:
            print_finding(finding, args.all)
        if not report:
            print("  Bỏ qua M1, M7, K1-K5: chưa có báo cáo (thêm --report)")
        elif any(c.get("isCalculated") and not c.get("expression") for c in model["columns"]):
            print("  Lưu ý M7: model này không kèm công thức cột tính toán, nên có thể báo thừa nhầm")

    for (name_a, a), (name_b, b) in combinations(models, 2):
        shared, different = compare_models(a, b)
        print(f"\n[So sánh] {name_a} và {name_b}: {shared} measure trùng tên")
        if different:
            print_finding((WARN, "C1", "trùng tên nhưng khác công thức", different), args.all)
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
