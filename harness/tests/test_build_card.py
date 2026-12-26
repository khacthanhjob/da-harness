import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_model import check_card_rows  # noqa: E402
from build_card import add_card, parse_origin, plan_cards  # noqa: E402
from project_config import ProjectConfig  # noqa: E402
from report_refs import load_refs  # noqa: E402

CONFIG = ProjectConfig({"language": "en", "cardPeriods": ["PY", "YoY ToDate"], "maxDateMeasure": "Last", "lowerIsBetter": ["metric b"]})


def new_model():
    return {
        "tables": [], "columns": [],
        "measures": [{"name": n, "tableName": "KPI", "expression": "1"} for n in ("Metric A", "Metric B", "Last")],
    }


def make_plan(model, config=CONFIG):
    plan = plan_cards(model, ["Metric A", "Metric B"], config["cardPeriods"], config)
    plan["originTables"] = {m["name"].lower(): m["tableName"] for m in model["measures"]}
    return plan


class PlanTest(unittest.TestCase):
    def test_titles_are_shared(self):
        names = [m["name"] for m in make_plan(new_model())["measures"]]
        self.assertEqual(len(names), len(set(names)))
        # 2 measures x 2 periods x 6 own layers + 2 shared titles
        self.assertEqual(len(names), 26)

    def test_every_template_fills_in_for_both_styles(self):
        periods = ["PY", "PM", "PD", "YoY", "YoY Full", "YoY ToDate", "YTD", "MTD", "QTD"]
        for style, language in (("modern", "vi"), ("prefix", "en")):
            config = ProjectConfig({"style": style, "language": language, "cardPeriods": periods, "maxDateMeasure": "Last"})
            for measure in make_plan(new_model(), config)["measures"]:
                self.assertNotRegex(measure["expression"] + measure["formatStringExpression"], r"[{}]")

    def test_project_must_choose_periods_and_language(self):
        for missing in ({"language": "en"}, {"cardPeriods": ["PY"]}):
            with self.assertRaises(ValueError):
                make_plan(new_model(), ProjectConfig(missing))

    def test_color_direction(self):
        dax = {m["name"]: m["expression"] for m in make_plan(new_model())["measures"]}
        good, bad = CONFIG["cardColors"]["good"], CONFIG["cardColors"]["bad"]
        self.assertIn(f'diff > 0, "{good}"', dax["# Color Metric A Diff PY"])
        self.assertIn(f'diff > 0, "{bad}"', dax["# Color Metric B Diff PY"])

    def test_percentage_changes_in_points(self):
        for style in ("modern", "prefix"):
            model = new_model()
            model["measures"][0]["formatString"] = "0.0%"
            config = ProjectConfig({"style": style, "language": "en", "cardPeriods": ["PY"]})
            measures = {(m["layerKey"], "Metric A" in m["name"]): m for m in make_plan(model, config)["measures"]}
            self.assertIn(' pp"""', measures["change", True]["formatStringExpression"])
            self.assertNotIn(" pp", measures["change", False]["formatStringExpression"])
            self.assertEqual(measures["compare", True]["formatString"], "0.0%")
            known = {m["name"] for m in measures.values()} | {"Metric A", "Metric B"}
            for measure in measures.values():
                self.assertLessEqual(set(measure["dependsOnMeasures"]), known)

    def test_compared_value_and_change_stay_numbers(self):
        for language in ("vi", "en"):
            config = ProjectConfig({"language": language, "cardPeriods": ["PY"]})
            for measure in make_plan(new_model(), config)["measures"]:
                if measure["layerKey"] in ("compare", "change"):
                    self.assertNotIn('"', measure["expression"])
                    self.assertEqual(measure["formatString"], "")
                    self.assertIn("RETURN", measure["formatStringExpression"])

    def test_origin_label(self):
        self.assertEqual(parse_origin("# Metric B=Chỉ số B"), ("# Metric B", "Chỉ số B"))
        self.assertEqual(parse_origin("# Metric B"), ("# Metric B", "Metric B"))


class CardTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.report = Path(folder.name)
        page = self.report / "definition/pages/p/page.json"
        page.parent.mkdir(parents=True)
        page.write_text(json.dumps({"displayName": "Kho", "width": 1000, "height": 700}), encoding="utf-8")

    def add(self, model, page="kho", **place):
        return add_card(self.report, page, make_plan(model), ["Chỉ số A", "Chỉ số B"], place)

    def test_needs_the_measures_and_the_page(self):
        model = new_model()
        with self.assertRaises(ValueError):
            self.add(model)
        model["measures"] += make_plan(model)["measures"]
        with self.assertRaises(ValueError):
            self.add(model, page="Khác")

    def test_card_uses_every_needed_measure_and_keeps_its_place(self):
        model = new_model()
        model["measures"] += make_plan(model)["measures"]
        self.add(model, x=50)
        path = self.add(model)
        self.assertEqual(json.loads(path.read_text(encoding="utf-8"))["position"]["x"], 50)
        used = set(load_refs(self.report).places)
        self.assertLessEqual({"Metric A", "Metric B", "# Compare Metric A PY", "# Change Metric B YoY ToDate",
                              "# Color Metric B Diff YoY ToDate"}, used)
        self.assertLessEqual(used, {m["name"] for m in model["measures"]})
        self.assertEqual(len(list(self.report.glob("definition/pages/p/visuals/*"))), 1)

    def test_generated_cards_follow_the_measure_rules(self):
        for style in ("modern", "prefix"):
            model = {**new_model(), "relationships": []}
            model["measures"][0]["formatString"] = "0.0%"
            config = ProjectConfig({"style": style, "language": "en", "cardPeriods": ["PY", "YoY Full"]})
            plan = make_plan(model, config)
            model["measures"] += [{**m, "action": "skip"} for m in plan["measures"]]
            add_card(self.report, "kho", make_plan(model, config), ["Chỉ số A", "Chỉ số B"], {})
            refs = load_refs(self.report)
            self.assertEqual(len(refs.card_rows), 4)
            # The period is alone on the left; the compared value and its change stand next to each other.
            self.assertFalse(any(row.in_title for row in refs.card_rows))
            self.assertTrue(all("Compare" in row.value and "Change" in row.label for row in refs.card_rows))
            self.assertEqual(check_card_rows(model, refs), [])


if __name__ == "__main__":
    unittest.main()
