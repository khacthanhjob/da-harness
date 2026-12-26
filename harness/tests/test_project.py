import json
import sys
import tempfile
import unittest
from pathlib import Path

HARNESS = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(HARNESS), str(HARNESS / "scripts")]
from automate_measures import generate_measure_plan, load_templates  # noqa: E402
from build_measure_graph import build_graph_from_model  # noqa: E402
from extract_model import find_matching_instance  # noqa: E402
from init_project import install  # noqa: E402
from project_config import ConfigError, ProjectConfig, load_config  # noqa: E402

MODEL = {
    "tables": [{"name": "TableA", "columnCount": 5}, {"name": "KPI", "columnCount": 1}],
    "columns": [{"tableName": "TableA", "name": "Amount"}],
    "measures": [{"name": "Metric A", "tableName": "KPI", "expression": "SUM(TableA[Amount])"}],
    "relationships": [],
}


def plan(**kwargs):
    templates = load_templates(ProjectConfig().templates_path)
    options = {"origin_name": "Metric A", "periods": ["YoY"], "layers": ["period"], **kwargs}
    return generate_measure_plan(MODEL, templates=templates, **options)["measures"]


class ConfigTest(unittest.TestCase):
    def test_found_from_subfolder(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "harness.json").write_text('{"reportName": "Kho"}', encoding="utf-8")
            (root / "a" / "b").mkdir(parents=True)
            config = load_config(root / "a" / "b")
            self.assertEqual((config["reportName"], config.output_dir), ("Kho", root / "output"))

    def test_unknown_setting_is_rejected(self):
        with self.assertRaises(ConfigError):
            ProjectConfig({"reportname": "x"})

    def test_table_roles_come_from_config(self):
        role = lambda config: build_graph_from_model(MODEL, config=config)[0].nodes["table:TableA"]["role"]
        self.assertEqual(role(ProjectConfig()), "dimension")
        self.assertEqual(role(ProjectConfig({"factTables": ["tablea"]})), "fact")


class RoleTest(unittest.TestCase):
    def roles(self, config=None, **measures):
        model = {**MODEL, "measures": [
            {"name": n, "tableName": "KPI", "expression": e, "formatString": f} for n, (e, f) in measures.items()]}
        graph = build_graph_from_model(model, config=config)[0]
        return {d["label"]: d["role"] for _, d in graph.nodes(data=True) if d["nodeType"] == "measure"}

    def test_roles_come_from_the_formula(self):
        shift = "CALCULATE([A], PREVIOUSYEAR('Date'[Date]))"
        roles = self.roles(
            A=("SUM(TableA[Amount])", "0"), Sum=("[A] + 1", "0"), Share=("DIVIDE([A], [Sum])", "0.0%"),
            Before=(shift, "0"), OnBefore=("[Before] * 2", "0"),
            Pick=("VAR s = SELECTEDVALUE(P[x]) RETURN SWITCH(s, 1, [A])", "0"), OnPick=("[Pick] * 2", "0"))
        self.assertEqual(roles, {
            "A": "origin", "Sum": "origin", "Share": "ratio", "Before": "period_shift", "OnBefore": "derived",
            "Pick": "dynamic", "OnPick": "dynamic"})

    def test_project_can_set_a_role(self):
        self.assertEqual(self.roles(ProjectConfig({"measureRoles": {"a": "helper"}}), A=("1", "0")), {"A": "helper"})
        with self.assertRaises(ConfigError):
            self.roles(ProjectConfig({"measureRoles": {"A": "wrong"}}), A=("1", "0"))


class PlanTest(unittest.TestCase):
    def test_periods_are_never_assumed(self):
        with self.assertRaises(ValueError):
            plan(periods=[])

    def test_existing_origin_keeps_its_table(self):
        self.assertEqual(plan(new_origin_table="Other")[0]["tableName"], "KPI")

    def test_new_origin_needs_a_table(self):
        with self.assertRaises(ValueError):
            plan(origin_name="Metric B", origin_dax="1")
        self.assertEqual(plan(origin_name="Metric B", origin_dax="1", new_origin_table="KPI")[0]["tableName"], "KPI")

    def test_maxdate_needs_a_measure(self):
        with self.assertRaises(ValueError):
            plan(yoy_mode="maxdate")
        dax = plan(yoy_mode="maxdate", max_date_measure="Last Date")[0]["expression"]
        self.assertIn("VAR last_date = CALCULATE([Last Date], REMOVEFILTERS())", dax)
        self.assertIn("<= EDATE(last_date, -12)", dax)


    def test_two_kinds_of_same_period_get_separate_measures(self):
        both = plan(
            periods=["YoY Full", "YoY ToDate"], layers=["period", "diff", "diff_pct", "label"],
            max_date_measure="Last Date",
        )
        self.assertEqual(len({m["name"] for m in both}), 8)
        dax = {m["name"]: m["expression"] for m in both}
        self.assertNotIn("Last Date", dax["Metric A YoY Full"])
        self.assertIn("EDATE(last_date, -12)", dax["Metric A YoY ToDate"])
        self.assertIn("[Metric A YoY ToDate]", dax["Metric A Diff % YoY ToDate"])
        with self.assertRaises(ValueError):
            plan(periods=["YoY ToDate"])


class InstanceTest(unittest.TestCase):
    def test_no_name_never_guesses_between_reports(self):
        a, b = {"name": "A"}, {"name": "B"}
        self.assertEqual(find_matching_instance([a], ""), a)
        self.assertIsNone(find_matching_instance([a, b], ""))


class InstallTest(unittest.TestCase):
    def test_install_then_update_keeps_project_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            target = Path(tmp)
            (target / ".mcp.json").write_text('{"mcpServers": {"other": {"command": "x"}}}')
            (target / "CLAUDE.md").write_text("mine")
            install(target, "Kho")
            self.assertTrue((target / "harness/scripts/project_config.py").is_file())
            self.assertEqual(load_config(target)["reportName"], "Kho")
            servers = json.loads((target / ".mcp.json").read_text())["mcpServers"]
            self.assertEqual(set(servers), {"other", "powerbi-modeling-mcp"})

            (target / "harness.json").write_text('{"reportName": "Changed"}')
            (target / "harness/design/mine.json").write_text("{}")
            install(target, "Kho")
            self.assertEqual(load_config(target)["reportName"], "Changed")
            self.assertEqual((target / "CLAUDE.md").read_text(), "mine")
            self.assertTrue((target / "harness/design/mine.json").is_file())

    def test_refuses_itself_and_foreign_harness_folder(self):
        with self.assertRaises(ValueError):
            install(HARNESS.parent)
        with tempfile.TemporaryDirectory() as tmp:
            (Path(tmp) / "harness").mkdir()
            with self.assertRaises(ValueError):
                install(Path(tmp))


if __name__ == "__main__":
    unittest.main()
