import copy
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
sys.path.insert(0, str(Path(__file__).resolve().parent))
from group_columns import group_columns, read_groups  # noqa: E402
from project_config import ConfigError, ProjectConfig  # noqa: E402
from test_pair_columns import MODEL, column, table  # noqa: E402

ONE = {"name": "one", "colors": ["#EEEEFF", "#AAAAFF"], "measures": ["A", "Ratio"]}
TWO = {"name": "two", "colors": ["#EEFFEE", "#AAFFAA"], "measures": ["B"]}
GROUPS = read_groups(ProjectConfig({"measureGroups": [TWO, ONE]}))


def order(visual):
    return [p["queryRef"] for p in visual["query"]["queryState"]["Values"]["projections"]]


def colors(visual):
    found = {}
    for item in visual["objects"]["values"]:
        rule = item["properties"]["backColor"]["solid"]["color"]["expr"]["FillRule"]["FillRule"]["linearGradient2"]
        found[item["selector"]["metadata"]] = rule["max"]["color"]["Literal"]["Value"].strip("'")
    return found


class GroupColumnsTest(unittest.TestCase):
    def test_groups_stand_together_and_companions_follow_their_measure(self):
        visual = table(column("x", "Column"), column("A"), column("A %"), column("B"), column("A PY"), column("Ratio"))
        self.assertTrue(group_columns(visual, MODEL, GROUPS))
        self.assertEqual(order(visual), ["t.x", "t.A", "t.A %", "t.Ratio", "t.B", "t.A PY"])
        self.assertEqual(colors(visual), {
            "t.A": "#AAAAFF", "t.A %": "#AAAAFF", "t.Ratio": "#AAAAFF", "t.B": "#AAFFAA"})
        before = copy.deepcopy(visual)
        self.assertEqual(group_columns(visual, MODEL, GROUPS), set())
        self.assertEqual(visual, before)

    def test_a_color_with_its_own_meaning_is_kept(self):
        own = {"properties": {"backColor": {"solid": {"color": {"expr": {"Measure": {"Property": "Color"}}}}}},
               "selector": {"data": [{"dataViewWildcard": {"matchingOption": 1}}], "metadata": "t.A"}}
        visual = table(column("A"), values=[copy.deepcopy(own)])
        self.assertEqual(group_columns(visual, MODEL, GROUPS), set())
        self.assertEqual(visual["objects"]["values"], [own])

    def test_tables_without_a_grouped_measure_stay_as_they_are(self):
        visual = table(column("A PY"), column("x", "Column"))
        self.assertEqual(group_columns(visual, MODEL, GROUPS), set())
        self.assertEqual(order(visual), ["t.A PY", "t.x"])

    def test_wrong_settings(self):
        for groups in ([], [ONE, {**TWO, "measures": ["A"]}], [{**ONE, "colors": ["#AAAAFF"]}]):
            with self.assertRaises(ConfigError):
                read_groups(ProjectConfig({"measureGroups": groups}))


if __name__ == "__main__":
    unittest.main()
