import sys
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
from check_card_values import FORMAT, check_rows, date_ranges, rate_shown, read_shown  # noqa: E402
from project_config import ProjectConfig  # noqa: E402
from report_refs import CardRow  # noqa: E402

GREEN, RED = "#1E7B34", "#C62828"


def codes(main, compared, change, color=None, **settings):
    row = CardRow("Trang", "A", "Compare", "Label", {"Color"} if color else set(), in_title=True)
    values = {"A": main, "Compare": compared, "Label": change, "Color": color}
    return [code for _, code, _, _ in check_rows([row], {"kỳ": values}, ProjectConfig(settings))]


class CardValuesTest(unittest.TestCase):
    def test_read_shown(self):
        def number(text):
            shown = read_shown(text)
            return shown and (round(shown.value, 6), shown.kind, shown.arrow)
        self.assertEqual(number("Năm 2025: 195.0 tỷ"), (195e9, "number", 0))
        self.assertEqual(number("Đến 11/10/2024: 1,234"), (1234, "number", 0))
        self.assertEqual(number("Kỳ: 1.234,5"), (1234.5, "number", 0))
        self.assertEqual(number("-94% ▼"), (-0.94, "percent", -1))
        self.assertEqual(number("2.5 điểm % ▲"), (0.025, "points", 1))
        self.assertIsNone(number("Năm 2025: –"))
        self.assertIsNone(number(None))

    def test_rows_that_agree(self):
        self.assertEqual(codes(10.6e9, "LM: 11.4bn", -0.0686), [])
        self.assertEqual(codes(120, "PY: 100", "20% ▲", GREEN), [])
        self.assertEqual(codes(80, 100, "20% ▼"), [])  # without a minus sign
        self.assertEqual(codes(80, "PY: 100", "-20 ▼"), [])
        self.assertEqual(codes(80, "Mục tiêu: 100", "80%"), [])
        self.assertEqual(codes(0.22, "PY: 20.0%", "2.0 điểm % ▲"), [])
        self.assertEqual(codes(120, "PY: –", "–"), [])
        self.assertEqual(codes(None, "PY: 100", "-100% ▼"), [])
        self.assertEqual(codes(-50, "PY: -100", "50% ▲"), [])

    def test_conflicts(self):
        self.assertEqual(codes(120, "PM: 100", "50% ▲"), ["K6"])  # change against another period
        self.assertEqual(codes(120, "PY: 100", "20% ▼"), ["K7"])
        self.assertEqual(codes(120, "PY: 100", "20% ▲", RED), ["K7"])
        self.assertEqual(codes(120, "PY: 100", "20% ▲", GREEN, lowerIsBetter=["A"]), ["K7"])
        self.assertEqual(codes(120, "PY: 100", "20% ▲", RED, lowerIsBetter=["A"]), [])
        self.assertEqual(codes(120, "PY: –", "20% ▲"), ["K8"])
        self.assertEqual(codes(120, "PY: 100", "–"), ["K8"])

    def test_change_as_a_number_with_a_dynamic_format(self):
        def text(rate):
            return f'"(+"#,0" | {rate} ▲)";"(-"#,0" | {rate} ▼)";"("#,0" | {rate})"'

        def found(main, compared, change, format_string):
            values = {"A": main, "PY": compared, "Change": change, "Change" + FORMAT: format_string}
            return [f[1] for f in check_rows([CardRow("Trang", "A", "PY", "Change", set())], {"kỳ": values})]

        self.assertEqual(rate_shown(-20, text("20.0%"))[2:], ("percent", -1))
        self.assertIsNone(rate_shown(20, text(">999%")))
        self.assertEqual(found(80, 100, -20, text("20.0%")), [])
        self.assertEqual(found(80, 100, -20, text("20,0%")), [])
        self.assertEqual(found(80, 100, -20, text("35.0%")), ["K6"])  # rate of another period
        self.assertEqual(found(80, 100, -35, text("20.0%")), ["K6"])
        self.assertEqual(found(80, 100, -20, '"(+"#,0" | 20.0% ▲)"'), ["K7"])
        self.assertEqual(found(80, None, None, None), [])

    def test_up_and_down_need_different_colors(self):
        row = CardRow("Trang", "A", "PY", "Label", {"Color"})
        results = {"một": {"A": 120, "PY": 100, "Label": "20% ▲", "Color": "#111111"},
                   "hai": {"A": 80, "PY": 100, "Label": "-20% ▼", "Color": "#111111"}}
        self.assertEqual([f[1] for f in check_rows([row], results)], ["K7"])

    def test_two_periods_with_the_same_value(self):
        rows = [CardRow("Trang", "A", name, "Label", set(), in_title=True) for name in ("PM", "PY")]
        values = {"A": 120, "PM": "PM: 100", "PY": "PY: 100", "Label": "20% ▲"}
        self.assertEqual([f[1] for f in check_rows(rows, {"kỳ": values})], ["K9"])
        self.assertEqual(check_rows(rows, {"kỳ": {**values, "PY": "PY: 100.4"}}), [])

    def test_date_ranges(self):
        ranges = list(date_ranges(date(2024, 1, 31)).values())
        self.assertIn((date(2023, 12, 1), date(2023, 12, 31)), ranges)
        self.assertIn((date(2022, 12, 1), date(2022, 12, 31)), ranges)
        self.assertTrue(all(start <= end for start, end in date_ranges(date(2024, 2, 29)).values()))


if __name__ == "__main__":
    unittest.main()
