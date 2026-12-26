import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from pair_columns import Model, column_pairs, pair_columns  # noqa: E402


def measure(name, expression, format_string="#,0"):
    return {"name": name, "expression": expression, "formatString": format_string}


MODEL = Model({"tables": [], "columns": [], "measures": [
    measure("A", "SUM(t[x])"), measure("B", "SUM(t[x])"),
    measure("A PY", "LastYear([A])"),
    measure("A %", "DIVIDE([A] - [A PY], [A PY])", "0.0%"),
    measure("Ratio", "DIVIDE([A], [B])", "0.0%"),
]})


def column(name, kind="Measure"):
    return {"queryRef": f"t.{name}", "field": {kind: {"Property": name}}}


def table(*columns, kind="pivotTable", **objects):
    return {"visualType": kind, "objects": objects, "query": {"queryState": {"Values": {"projections": list(columns)}}}}


SHARE = {"queryRef": "share", "field": {"Arithmetic": {
    "Left": {"Measure": {"Property": "A"}}, "Right": {"ScopedEval": {"Expression": {"Measure": {"Property": "A"}}}}}}}


class PairColumnsTest(unittest.TestCase):
    def pairs(self, *columns):
        return list(column_pairs(table(*columns), MODEL))

    def test_only_a_percentage_of_the_measure_before_it_is_a_companion(self):
        self.assertEqual(self.pairs(column("A"), SHARE, column("A %"), column("B")), [("t.A", ["share", "t.A %"])])
        self.assertEqual(self.pairs(column("B"), column("A %")), [])
        self.assertEqual(self.pairs(column("A"), column("Ratio")), [])  # a metric of its own
        self.assertEqual(self.pairs(column("A"), column("A PY")), [])  # not a percentage
        self.assertEqual(self.pairs(column("A"), column("B"), column("A %")), [])
        self.assertEqual(self.pairs(column("x", "Column"), column("A")), [])

    def test_format_keeps_other_settings_and_is_stable(self):
        units = {"properties": {"labelDisplayUnits": {"expr": {"Literal": {"Value": "1000000D"}}}},
                 "selector": {"metadata": "t.A"}}
        visual = table(column("A"), column("A %"), column("B"), columnFormatting=[units])
        self.assertEqual(pair_columns(visual, MODEL, 64), {"t.A", "t.A %"})
        formats = {i["selector"]["metadata"]: i["properties"] for i in visual["objects"]["columnFormatting"]}
        self.assertEqual(set(formats), {"t.A", "t.A %"})
        self.assertIn("labelDisplayUnits", formats["t.A"])
        self.assertEqual(formats["t.A"]["alignment"]["expr"]["Literal"]["Value"], "'Right'")
        self.assertEqual(formats["t.A %"]["alignment"]["expr"]["Literal"]["Value"], "'Left'")
        self.assertIn("styleTotal", formats["t.A %"])
        self.assertEqual([i["selector"]["metadata"] for i in visual["objects"]["columnWidth"]], ["t.A %"])
        before = copy.deepcopy(visual)
        self.assertEqual(pair_columns(visual, MODEL, 64), set())
        self.assertEqual(visual, before)

    def test_other_visuals_stay_as_they_are(self):
        visual = table(column("A"), column("A %"), kind="lineChart")
        self.assertEqual(pair_columns(visual, MODEL, 64), set())
        self.assertEqual(visual["objects"], {})


if __name__ == "__main__":
    unittest.main()
