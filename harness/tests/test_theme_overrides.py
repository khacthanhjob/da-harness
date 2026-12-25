import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from apply_theme_overrides import merge  # noqa: E402


class MergeTest(unittest.TestCase):
    def test_keeps_other_settings(self):
        base = {"name": "T", "card": {"divider": [{"$id": "default", "show": True, "dividerWidth": 2}], "value": [{}]}}
        result = merge(base, {"card": {"divider": [{"$id": "default", "show": False}]}})
        self.assertEqual(result["card"]["divider"], [{"$id": "default", "show": False, "dividerWidth": 2}])
        self.assertEqual((result["name"], result["card"]["value"]), ("T", [{}]))

    def test_adds_missing_parts(self):
        override = {"card": {"divider": [{"$id": "default", "show": False}]}}
        self.assertEqual(merge({"name": "T"}, override), {"name": "T", **override})
        self.assertEqual(len(merge({"card": {"divider": [{"$id": "other"}]}}, override)["card"]["divider"]), 2)


if __name__ == "__main__":
    unittest.main()
