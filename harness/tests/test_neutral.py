"""The harness says how to build a dashboard, never what it shows.

Fails when a metric, business term, report name or design choice of one project gets into harness/.
Put it in the project's harness.json, or use neutral names such as "Measure A" and "Chỉ số A".
"""
import json
import re
import sys
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HARNESS / "scripts"))
from project_config import DEFAULTS  # noqa: E402

TEXT_FILES = {".py", ".md", ".json", ".js", ".txt", ".html"}
# Microsoft's server, installed packages, and this list itself.
SKIPPED = {"powerbi-modeling-mcp", "node_modules", "package-lock.json", "__pycache__", Path(__file__).name}
BUSINESS_TERMS = re.compile(
    r"\b(?:revenue|sales?|profit|margin rate|costs?|customers?|churn(?:ed)?|rebates?|discounts?|receivables?|invoices?"
    r"|doanh thu|doanh số|chi phí|lợi nhuận|khách hàng|bán hàng|công nợ|chiết khấu|đơn hàng|tồn kho|dòng tiền"
    r"|tỉnh|sản phẩm)\b", re.IGNORECASE)


def harness_files():
    for path in sorted(HARNESS.rglob("*")):
        if path.is_file() and path.suffix in TEXT_FILES and not SKIPPED & set(path.relative_to(HARNESS).parts):
            yield path


def sample_names():
    """Report, theme and measure names of the sample projects; none in a project that only has a copy."""
    names = set()
    for config_file in HARNESS.parent.glob("examples/*/harness.json"):
        config = json.loads(config_file.read_text(encoding="utf-8"))
        names |= {config.get("reportName"), Path(config.get("theme") or "").name}
        names |= {path.stem for path in config_file.parent.glob("source/*")}
        model = config_file.parent / "output/semantic_model.json"
        if model.is_file():
            names |= {m["name"].lstrip("# ") for m in json.loads(model.read_text(encoding="utf-8"))["measures"]}
    # Shorter names, such as "Zero" or "Measure", are ordinary words.
    names = sorted((re.escape(name) for name in names if name and len(name) > 8), key=len, reverse=True)
    return re.compile(rf"(?<!\w)(?:{'|'.join(names) or '(?!)'})(?!\w)", re.IGNORECASE)


class NeutralTest(unittest.TestCase):
    def test_no_business_terms_or_sample_names(self):
        names = sample_names()
        found = []
        for path in harness_files():
            for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
                hits = set(BUSINESS_TERMS.findall(line)) | set(names.findall(line))
                found += [f"{path.relative_to(HARNESS)}:{number}: {hit}" for hit in sorted(hits)]
        self.assertEqual(found, [], "\n" + "\n".join(found))

    def test_project_choices_have_no_default(self):
        choices = [
            "reportName", "language", "theme", "themeOverrides", "designRules", "periods", "cardPeriods",
            "lowerIsBetter", "maxDateMeasure", "fontFamily", "measureRoles", "helperMeasures", "factTables",
        ]
        self.assertEqual([name for name in choices if DEFAULTS[name]], [])
        self.assertEqual([k for k in ("logo", "updateMeasures", "filters") if DEFAULTS["header"][k]], [])


if __name__ == "__main__":
    unittest.main()
