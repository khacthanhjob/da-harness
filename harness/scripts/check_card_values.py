"""Check that the rows of KPI cards agree with their main measure (read-only).

First the formulas (K1-K5, see check_model.py), then the numbers: every row is calculated in the open report for
several date ranges, and what the reader sees is compared with the main measure:
  K6  the change does not follow from the main value and the compared value, for example two different periods
  K7  an arrow or color that points the other way than the numbers
  K8  a change without a compared value, or a compared value without a change
  K9  (reminder) two rows of one card that show the same compared value under different names
Rules: harness/design/MEASURE_RULES.md. build_card.py runs this by itself after adding a card.

Usage: python harness/scripts/check_card_values.py <Name.Report> [--page <page>] [--instance <window>]
The filters of the report are not applied. Exit code: 0 = no conflicts, 1 = conflicts, 2 = could not check.
"""
from __future__ import annotations

import argparse
import re
import sys
from datetime import date, timedelta
from pathlib import Path
from typing import Any, Callable, Dict, List, NamedTuple, Optional, Set, Tuple

sys.path.insert(0, str(Path(__file__).resolve().parent))
from build_measure_graph import detect_date_table  # noqa: E402
from check_model import ERROR, WARN, Finding, check_card_rows, print_finding  # noqa: E402
from extract_model import connect_to_model, extract_full_model  # noqa: E402
from pbi_mcp_client import PowerBIMCPClient  # noqa: E402
from project_config import ConfigError, ProjectConfig, load_config  # noqa: E402
from report_refs import CardRow, ReportRefs, load_refs  # noqa: E402

UP, DOWN = "▲↑", "▼↓"
UNITS = {
    "tỷ": 1e9, "tỉ": 1e9, "bn": 1e9, "b": 1e9, "triệu": 1e6, "tr": 1e6, "mn": 1e6, "m": 1e6,
    "nghìn": 1e3, "ngàn": 1e3, "k": 1e3,
}
NUMBER = re.compile(r"[-+−]?\s?\d[\d.,]*")
Values = Dict[str, Any]
# Key, next to the value of a measure, for the format string that it gets from its dynamic format.
FORMAT = " (format)"


class Shown(NamedTuple):
    """A number as the reader sees it."""
    value: float
    error: float  # at most this far from the exact number, because of rounding
    kind: str  # "number", "percent" or "points"
    arrow: int = 0


def parse_number(text: str) -> Tuple[float, int]:
    """'1,234.5' and '1.234,5' -> (1234.5, 1 decimal)."""
    digits = text.replace("−", "-").replace(" ", "").rstrip(".,")
    last = max(digits.rfind("."), digits.rfind(","))
    decimals = len(digits) - last - 1 if last >= 0 else 0
    # One kind of separator before exactly three digits separates thousands.
    if last < 0 or (decimals == 3 and len(set(re.findall(r"[.,]", digits))) == 1):
        return float(re.sub(r"[.,]", "", digits)), 0
    whole = re.sub(r"[.,]", "", digits[:last])
    return float(f"{whole or 0}.{digits[last + 1:]}"), decimals


def read_shown(value: Any) -> Optional[Shown]:
    """The number in a measure result; None if there is nothing to compare with."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return Shown(float(value), 0, "number")
    # The part before the colon names the period and may have a year in it.
    text = str(value).rpartition(":")[2]
    match = next(reversed(list(NUMBER.finditer(text))), None)
    if not match:
        return None
    number, decimals = parse_number(match.group())
    after = text[match.end():].strip().lower()
    word = re.match(r"[^\W\d_]*", after).group()
    kind, scale = "number", UNITS.get(word, 1)
    if after.startswith(("điểm", "pp", "pts")) or re.match(r"%\s*điểm", after):
        kind, scale = "points", 0.01
    elif after.startswith("%"):
        kind, scale = "percent", 0.01
    arrow = 1 if any(c in text for c in UP) else -1 if any(c in text for c in DOWN) else 0
    return Shown(number * scale, 0.5 * 10 ** -decimals * scale, kind, arrow)


def rate_shown(value: Any, format_string: Any) -> Optional[Shown]:
    """The rate in a format string such as '"(+"#,0" | 6.2% ▲)";"(-"#,0" | 6.2% ▼)"', in the part for this value."""
    if not isinstance(value, (int, float)) or not isinstance(format_string, str):
        return None
    parts = re.findall(r'(?:"[^"]*"|[^";])+', format_string)
    index = 1 if value < 0 else 2 if value == 0 else 0
    text = (parts[index] if index < len(parts) else parts[0] if parts else "").replace('"', "")
    rate = text.rpartition("|")[2] if "|" in text else ""
    if ">" in rate:
        return None  # only says that the rate is very high
    return read_shown(rate)


def follows(main: float, compared: Shown, change: Shown) -> bool:
    """Whether the change can be calculated from the two numbers, with the rounding of what is shown."""
    low, high = compared.value - compared.error, compared.value + compared.error
    if low <= 0 <= high:
        return True  # nothing to divide by
    growth: Callable[[float], float] = lambda c: (main - c) / abs(c)
    difference: Callable[[float], float] = lambda c: main - c
    share: Callable[[float], float] = lambda c: main / c
    if change.kind == "points":
        ways = [difference]
    elif change.kind == "percent":
        ways = [growth] if change.arrow else [growth, share]
    else:
        ways = [difference] if change.arrow else [growth, difference, share]
    for way in ways:
        ends = sorted((way(low), way(high)))
        slack = change.error + 1e-6 + 1e-4 * abs(change.value)
        signs = (change.value, -change.value) if change.arrow else (change.value,)
        if any(ends[0] - slack <= value <= ends[1] + slack for value in signs):
            return True
    return False


def check_rows(rows: List[CardRow], results: Dict[str, Values], config: Optional[ProjectConfig] = None) -> List[Finding]:
    """`results`: name of a date range -> measure -> value."""
    config = config or ProjectConfig()
    good, bad = (str(config["cardColors"].get(k, "")).upper() for k in ("good", "bad"))
    lower_is_better = {name.lower() for name in config.names("lowerIsBetter")}
    found: Dict[str, Dict[str, None]] = {"K6": {}, "K7": {}, "K8": {}, "K9": {}}
    colors: Dict[Tuple[str, str], Dict[int, Set[str]]] = {}
    seen: Dict[Tuple[str, str, str, float], CardRow] = {}
    for row in rows:
        for period, values in results.items():
            main, compared, change = (values.get(name) for name in (row.main, row.value, row.label))
            old, new = read_shown(compared), read_shown(change)
            where = f"{row.place}: [{row.main}], {period}: {compared!r} và {change!r}"
            if old is None or new is None:
                if new is not None or (old is not None and old.value and main is not None):
                    found["K8"][where] = None
                continue
            same = seen.setdefault((row.place, row.main, period, old.value), row)
            if old.value and same.value != row.value:
                found["K9"][f"{row.place}: [{row.main}], {period}: [{same.value}] và [{row.value}] đều là {compared!r}"] = None
            current = float(main or 0)
            if not follows(current, old, new):
                found["K6"][f"{where}, số chính {current:,.4g}"] = None
                continue
            rate = rate_shown(change, values.get(row.label + FORMAT))
            if rate and not follows(current, old, rate):
                found["K6"][f"{where}, số chính {current:,.4g}: tỉ lệ {rate.value:.1%} không khớp"] = None
                continue
            direction = 1 if current > old.value + old.error else -1 if current < old.value - old.error else 0
            if direction and -direction in (new.arrow, rate.arrow if rate else 0):
                found["K7"][f"{where}, số chính {current:,.4g}: mũi tên ngược chiều"] = None
            for name in row.colors:
                color = values.get(name)
                if direction and isinstance(color, str) and color:
                    color = color.upper()
                    colors.setdefault((row.place, row.main), {}).setdefault(direction, set()).add(color)
                    better = direction > 0
                    if row.main.lower() in lower_is_better:
                        better = not better
                    if color in (good, bad) and good != bad and (color == good) != better:
                        found["K7"][f"{where}: màu [{name}] ngược ý nghĩa tốt/xấu"] = None
    for (place, main), used in colors.items():
        if used.get(1, set()) & used.get(-1, set()):
            found["K7"][f"{place}: [{main}]: tăng và giảm cùng một màu"] = None
        if any(len(shades) > 1 for shades in used.values()):
            found["K7"][f"{place}: [{main}]: cùng chiều nhưng các dòng khác màu"] = None
    messages = {
        "K6": "thay đổi trên dòng phụ không khớp số chính và giá trị so sánh",
        "K7": "mũi tên hoặc màu mâu thuẫn với số chính",
        "K8": "có thay đổi mà không có giá trị so sánh, hoặc ngược lại",
        "K9": "hai dòng ghi kỳ khác nhau nhưng cùng một giá trị so sánh",
    }
    return [(WARN if code == "K9" else ERROR, code, messages[code], list(items)) for code, items in found.items() if items]


def date_ranges(last: date) -> Dict[str, Tuple[date, date]]:
    """Whole and unfinished periods: comparisons often go wrong in only one of them."""
    month = last.replace(day=1)
    before = month - timedelta(days=1)
    year_ago = before.replace(year=before.year - 1, day=1)
    return {
        "tháng cuối đến ngày có dữ liệu": (month, last),
        "trọn tháng trước đó": (before.replace(day=1), before),
        "từ đầu năm": (last.replace(month=1, day=1), last),
        "7 ngày cuối": (last - timedelta(days=6), last),
        "một tháng của năm trước": (year_ago, (year_ago + timedelta(days=31)).replace(day=1) - timedelta(days=1)),
    }


def query_rows(client: PowerBIMCPClient, query: str) -> List[Values]:
    request = {"operation": "Execute", "resultMode": "Inline", "query": query}
    result = client.call_tool("dax_query_operations", {"request": request})
    if not isinstance(result, dict) or "rows" not in (result.get("data") or {}):
        raise RuntimeError(f"không đọc được kết quả truy vấn: {str(result)[:300]}")
    return result["data"]["rows"]


def measure_results(
    client: PowerBIMCPClient, rows: List[CardRow], date_column: str, formats: Dict[str, str]
) -> Dict[str, Values]:
    """`formats`: measure -> DAX of its dynamic format string."""
    names = sorted({name for row in rows for name in (row.main, row.value, row.label, *row.colors)})

    def ref(name: str) -> str:
        return "[" + name.replace("]", "]]") + "]"

    any_main = " && ".join(f"ISBLANK({ref(main)})" for main in sorted({row.main for row in rows}))
    last = query_rows(client, f'EVALUATE ROW("d", MAXX(FILTER(VALUES({date_column}), NOT ({any_main})), {date_column}))')
    text = next(iter(last[0].values())) if last else None
    if not text:
        raise RuntimeError("các chỉ số chính chưa có dữ liệu theo ngày nào")
    results = {}
    keys = {f"m{i}": (name, ref(name)) for i, name in enumerate(names)}
    for i, name in enumerate(sorted({row.label for row in rows})):
        if formats.get(name) and "SELECTEDMEASURE" not in formats[name].upper():
            keys[f"f{i}"] = (name + FORMAT, f"({formats[name]})")
    columns = ", ".join(f'"{key}", {dax}' for key, (_, dax) in keys.items())
    for label, (start, end) in date_ranges(date.fromisoformat(str(text)[:10])).items():
        limits = [f"DATE({d.year}, {d.month}, {d.day})" for d in (start, end)]
        found = query_rows(client, f"EVALUATE CALCULATETABLE(ROW({columns}), "
                                   f"{date_column} >= {limits[0]} && {date_column} <= {limits[1]})")
        values = {key.strip("[]"): value for key, value in (found[0] if found else {}).items()}
        results[f"{label} ({start:%d/%m/%Y}-{end:%d/%m/%Y})"] = {
            name: values.get(key) for key, (name, _) in keys.items()}
    return results


def check_cards(
    model: Dict[str, Any], refs: ReportRefs, config: ProjectConfig, instance: str, page: Optional[str] = None
) -> Tuple[int, List[Finding]]:
    """Number of rows checked, and the conflicts in them."""
    names = {m["name"] for m in model["measures"]}
    rows = [r for r in refs.card_rows if not page or r.place.casefold() == page.casefold()]
    refs = ReportRefs(card_rows=rows)
    usable = [r for r in rows if {r.main, r.value, r.label, *r.colors} <= names]
    findings = check_card_rows(model, refs)
    if len(usable) < len(rows):
        findings.append((ERROR, "M1", "dòng phụ trỏ tới measure không còn trong model", sorted({
            f"{r.place}: [{r.main}]" for r in rows if r not in usable})))
    if usable:
        date_column = config["dateColumn"] or detect_date_table(model["tables"], model["columns"])["daxRef"]
        formats = {m["name"]: m.get("formatStringExpression") or "" for m in model["measures"]}
        with PowerBIMCPClient(readonly=True) as client:
            connect_to_model(client, target_name=instance, wait_seconds=15)
            findings += check_rows(usable, measure_results(client, usable, date_column, formats), config)
    return len(rows), findings


def report_findings(count: int, findings: List[Finding]) -> int:
    conflicts = [f for f in findings if f[1] != "K9"]  # K9 can be right for some date ranges: a person decides
    print(f"\nKiểm tra ngữ nghĩa {count} dòng phụ của card: "
          + ("không có dòng nào để kiểm tra." if not count else
             "có mâu thuẫn, cần sửa." if conflicts else "không có mâu thuẫn với chỉ số chính."))
    for finding in findings:
        print_finding(finding, True)
    return 1 if conflicts else 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("report", type=Path, help="PBIR .Report folder or a .pbix, open in Power BI Desktop.")
    parser.add_argument("--page", help="Only this page.")
    parser.add_argument("--instance", help="Power BI Desktop window name.")
    args = parser.parse_args()
    try:
        config = load_config()
        instance = args.instance or config["reportName"]
        refs = load_refs(args.report)
        model = extract_full_model(
            target_name=instance, output_json=config.output_dir / "semantic_model.json", wait_seconds=15)
        return report_findings(*check_cards(model, refs, config, instance, args.page))
    except (OSError, ConfigError, ValueError, KeyError, RuntimeError) as error:
        print(f"Không kiểm tra được card: {error}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
