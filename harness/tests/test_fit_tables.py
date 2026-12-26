import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from fit_tables import fit_table, measure_table  # noqa: E402
from pair_columns import literal  # noqa: E402


def field(name, kind="Measure"):
    return {"field": {kind: {"Property": name}}, "queryRef": f"T.{name}", "nativeQueryRef": name}


def table(names, objects=None, **roles):
    state = {"Values": {"projections": [field("Name", "Column"), *map(field, names)]}}
    state.update({role: {"projections": items} for role, items in roles.items()})
    return {"visualType": "tableEx", "query": {"queryState": state}, "objects": objects or {}}


class FitTablesTest(unittest.TestCase):
    NAMES = ["Orders", "Average value of an order", "Returned orders in period", "Share of returned orders"]

    def test_table_that_fits_is_left_alone(self):
        visual = table(self.NAMES)
        before = copy.deepcopy(visual)
        self.assertEqual(fit_table(visual, 1200).problem, "")
        self.assertEqual(visual, before)

    def test_wide_table_gets_widths_that_fit(self):
        visual = table(self.NAMES)
        self.assertEqual(fit_table(visual, 560).problem, "wide")
        after = measure_table(visual, 560)
        self.assertEqual(after.problem, "")
        self.assertGreater(sum(c.width for c in after.columns), after.room - len(after.columns))
        self.assertGreaterEqual(min(c.width for c in after.columns), 80)
        self.assertEqual(visual["objects"]["columnHeaders"], [{"properties": {"wordWrap": literal(True)}}])
        again = copy.deepcopy(visual)
        fit_table(again, 560)
        self.assertEqual(again, visual)

    def test_too_many_columns_and_fields_across(self):
        self.assertEqual(measure_table(table(self.NAMES), 300).problem, "crowded")
        self.assertEqual(measure_table(table(["A"], Columns=[field("Day", "Column")]), 1800).problem, "open")

    def test_widths_that_are_set_count(self):
        wide = {"columnWidth": [{"properties": {"value": literal(900)}, "selector": {"metadata": "T.A"}}]}
        self.assertEqual(measure_table(table(["A"], wide), 600).problem, "wide")
        default = {"columnHeaders": [{"properties": {"defaultColumnWidth": literal(400)}}]}
        self.assertEqual(measure_table(table(["A"], default), 600).problem, "")
        default["columnHeaders"][0]["properties"]["columnAdjustment"] = literal("fixedWidth")
        self.assertEqual(measure_table(table(["A"], default), 600).problem, "wide")

    def test_levels_of_a_matrix_share_a_column(self):
        rows = [field("A", "Column"), field("B", "Column")]
        self.assertEqual(len(measure_table(table([], Rows=rows), 600).columns), 2)
        tabular = {"general": [{"properties": {"layout": literal("Tabular")}}]}
        self.assertEqual(len(measure_table(table([], tabular, Rows=rows), 600).columns), 3)


if __name__ == "__main__":
    unittest.main()
