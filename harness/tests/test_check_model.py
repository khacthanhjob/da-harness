import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_model import check_card_rows, check_model, compare_models, unused_measures  # noqa: E402
from document_measures import render  # noqa: E402
from report_refs import CardRow, ReportRefs, card_rows, load_refs  # noqa: E402


def model(tables=(), columns=(), relationships=(), **measures):
    return {
        "tables": list(tables), "columns": list(columns), "relationships": list(relationships),
        "measures": [{"name": n, "tableName": "KPI", "expression": e, "description": "d"} for n, e in measures.items()],
    }


def used(*names):
    return ReportRefs(places={n: {"Trang / card"} for n in names})


def codes(m, report=None):
    return [code for _, code, _, _ in check_model(m, report, date(2026, 1, 1))]


class CheckModelTest(unittest.TestCase):
    def test_clean_model(self):
        self.assertEqual(codes(model(A="SUM(T[x])", B="DIVIDE([A], 2)"), used("B")), [])

    def test_missing_measure(self):
        self.assertEqual(codes(model(A="1"), used("A", "Gone")), ["M1"])
        report = used("A", "Own")
        report.own_measures = {"Own"}
        self.assertEqual(codes(model(A="1"), report), [])

    def test_duplicates_ignore_comments_but_not_text(self):
        self.assertEqual(codes(model(A="SUM( T[x] ) -- c", B="sum(T[x])")), ["M2"])
        self.assertEqual(codes(model(A='F("a b")', B='F("c d")')), [])

    def test_division(self):
        self.assertEqual(codes(model(A="[x] / [y]")), ["M3"])
        self.assertEqual(codes(model(A="[a/b] / 1000 // x / y", B='"1/2"')), [])

    def test_unused_variable_hides_the_365_warning(self):
        self.assertEqual(codes(model(A="VAR d = [m] - 365 RETURN [x]")), ["M4"])
        self.assertEqual(codes(model(A="VAR d = [m] - 365 RETURN d")), ["M5"])

    def test_two_kinds_of_same_period(self):
        whole = "CALCULATE([x], SAMEPERIODLASTYEAR(D[d]))"
        in_filter = "CALCULATE([x], FILTER(SAMEPERIODLASTYEAR(D[d]), D[d] <= [m]))"
        own_filter = "CALCULATE([x], SAMEPERIODLASTYEAR(D[d]), D[d] < [m])"
        self.assertEqual(codes(model(A=whole, B=in_filter)), ["M6"])
        self.assertEqual(codes(model(A=own_filter, B=in_filter)), [])
        named = model(**{"Metric A YoY Full": whole, "Metric A YoY ToDate": in_filter})
        self.assertEqual(codes(named), [])

    def test_unused_follows_measures_calculated_tables_and_bookmarks(self):
        field_parameter = {"name": "P", "partitionDetails": [
            {"sourceType": "Calculated", "expression": "{(\"c\", NAMEOF('KPI'[C]), 0)}"}]}
        m = model(tables=[field_parameter], A="[B]", B="1", C="2", D="3", E="4")
        report = used("A")
        report.bookmarks = {"D"}
        self.assertEqual(unused_measures(m, report), ["E"])

    def test_card_rows(self):
        m = model(A="1", PY="CALCULATE([A], T[x])", Diff="[A] - [PY]", Other="2", OtherDiff="[Other] - 3",
                  Good="DIVIDE([Diff], [PY])", ByCurrent="DIVIDE([Diff], [A])", Points="FORMAT([Diff], \"0\")",
                  Foreign="DIVIDE([OtherDiff], [Other])")

        def found(label, color="Diff"):
            report = ReportRefs(card_rows=[CardRow("Trang", "A", "PY", label, {color})])
            return [code for _, code, _, _ in check_card_rows(m, report)]

        self.assertEqual(found("Good"), [])
        self.assertEqual(found("Points"), [])
        self.assertEqual(found("Foreign"), ["K1"])
        self.assertEqual(found("Good", "OtherDiff"), ["K2"])
        self.assertEqual(found("Good", "PY"), ["K2"])
        self.assertEqual(found("ByCurrent"), ["K3"])

    def test_compared_value_as_text(self):
        m = model(A="1", PY="CALCULATE([A], T[x])", Label="DIVIDE([A] - [PY], [PY])", Text='FORMAT([PY], "0")',
                  Direct='FORMAT(LastMonth([A]), "0")', B="2", OtherText='FORMAT([B], "0")', PM="CALCULATE([A], T[y])")

        def found(value, *more):
            rows = [CardRow("Trang", "A", value, "Label", set()), *more]
            return [code for _, code, _, _ in check_card_rows(m, ReportRefs(card_rows=rows))]

        self.assertEqual(found("Text"), [])
        self.assertEqual(found("Direct"), [])
        self.assertEqual(found("PM"), ["K1"])
        self.assertEqual(found("OtherText"), ["K1"])
        self.assertEqual(found("OtherText", CardRow("Trang", "B", "B", "OtherText", set())), ["K4"])

    def test_formats_and_functions_count_as_dependencies(self):
        m = model(A="1", PY="LastYear([A])", Rate="Growth ([A])", Change="[A] - [PY]", Other="LastYear([B])", B="2")
        m["measures"][3]["formatStringExpression"] = "Text([Rate])"

        def found(value, color):
            rows = [CardRow("Trang", "A", value, "Change", {color})]
            return [code for _, code, _, _ in check_card_rows(m, ReportRefs(card_rows=rows))]

        self.assertEqual(found("PY", "Rate"), [])
        self.assertEqual(found("PY", "Other"), ["K2"])
        self.assertEqual(found("PY", "PY"), ["K2"])
        self.assertNotIn("Rate", unused_measures(m, ReportRefs(places={"Change": {"x"}})))

    def test_title_with_the_compared_value(self):
        m = model(A="1", PY="CALCULATE([A], T[x])", Diff="[A] - [PY]", Label="DIVIDE([Diff], [PY])", Title='"t"',
                  Compare="[Title] & [PY]", Other="2", OtherLabel="[Other] - 3")

        def found(title, label, color):
            report = ReportRefs(card_rows=[CardRow("Trang", "A", title, label, {color}, in_title=True)])
            return [code for _, code, _, _ in check_card_rows(m, report)]

        self.assertEqual(found("Compare", "Label", "Diff"), [])
        self.assertEqual(found("Compare", "OtherLabel", "Diff"), ["K1"])
        self.assertEqual(found("Compare", "Label", "A"), ["K2"])
        self.assertEqual(found("Title", "PY", "A"), [])

    def test_rows_of_another_measure_and_circles(self):
        def found(m, *rows):
            return [code for _, code, _, _ in check_card_rows(m, ReportRefs(card_rows=list(rows)))]

        texts = {"A": "1", "B": "2", "BPY": "CALCULATE([B], T[x])", "BText": '"PY: " & [BPY]', "Label": "[A] - 1",
                 "BLabel": "[B] - [BPY]", "Direct": '"LM: " & LastMonth([A])'}
        own = CardRow("Trang", "B", "BText", "BLabel", set(), in_title=True)
        self.assertEqual(found(model(**texts), own, CardRow("Trang", "A", "BText", "Label", set(), in_title=True)), ["K4"])
        self.assertEqual(found(model(**texts), CardRow("Trang", "A", "Direct", "Label", set(), in_title=True)), [])
        circle = model(A="IF([Color] = 1, 1)", PY="CALCULATE([A], T[x])", Label="DIVIDE([A] - [PY], [PY])", Color="1")
        self.assertIn("K5", found(circle, CardRow("Trang", "A", "PY", "Label", {"Color"})))

    def test_leftover_card_settings_are_ignored(self):
        def field(name):
            return {"expr": {"Measure": {"Property": name}}}

        def entry(main, row, **properties):
            return {"selector": {"metadata": main, "id": row}, "properties": properties}

        visual = {
            "visualType": "cardVisual",
            "projections": {"Data": [{"queryRef": "T.Old name"}]},
            "prototypeQuery": {"Select": [{"Name": "T.Old name", "Measure": {"Property": "A"}}]},
            "objects": {
                "referenceLabel": [entry("T.Old name", "1", value=field("PY")), entry("T.Old name", "2"),
                                   entry("T.Old name", "3", value=field("Share")), entry("T.Gone", "4", value=field("X"))],
                "referenceLabelDetail": [entry("T.Old name", i, detailValue=field("Label")) for i in "123"]
                + [entry("T.Old name", "3", show={"expr": {"Literal": {"Value": "false"}}}),
                   entry("T.Gone", "4", detailValue=field("Label"))],
            },
        }
        self.assertEqual(list(card_rows(visual, "Trang")), [CardRow("Trang", "A", "PY", "Label", set())])

    def test_expired_date_table(self):
        def dates(year):
            return {"name": "Date", "partitionDetails": [
                {"sourceType": "M", "expression": f"#date(2020, 1, 1), #date({year}, 12, 31)"}]}
        self.assertEqual(codes(model(tables=[dates(2025)])), ["M11"])
        self.assertEqual(codes(model(tables=[dates(2030)])), [])

    def test_compare(self):
        self.assertEqual(compare_models(model(A="1", B="[x]", C="1"), model(A="2", B="[X] ")), (2, ["A"]))

    def test_dictionary(self):
        text = render(model(A="[B]", B="1"), used("A"), "Kho")
        self.assertIn("- Dùng ở: Trang / card\n- Dựa trên: B", text)
        self.assertIn("- Dùng ở: gián tiếp", text)


class PbirRefsTest(unittest.TestCase):
    def test_reads_visuals_and_own_measures(self):
        with tempfile.TemporaryDirectory() as tmp:
            definition = Path(tmp) / "definition"
            visual_dir = definition / "pages" / "p" / "visuals" / "v"
            visual_dir.mkdir(parents=True)
            ref = {"field": {"Measure": {"Expression": {"SourceRef": {"Entity": "KPI"}}, "Property": "A"}}}
            files = {
                definition / "report.json": {},
                definition / "reportExtensions.json": {"entities": [{"measures": [{"name": "Own"}]}]},
                definition / "pages" / "p" / "page.json": {"displayName": "Kho"},
                visual_dir / "visual.json": {"visual": {"visualType": "card", "query": ref}},
            }
            for path, data in files.items():
                path.write_text(json.dumps(data), encoding="utf-8")
            refs = load_refs(Path(tmp))
        self.assertEqual(refs.places, {"A": {"Kho / card"}})
        self.assertEqual(refs.own_measures, {"Own"})


if __name__ == "__main__":
    unittest.main()
