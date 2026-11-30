import unittest

from researched_story import compile_layout


class SpokenDivisionCardTests(unittest.TestCase):
    def test_complete_equation_precedes_its_whole_number_result(self):
        layout = {"kind": "rule-card", "rows": ["Calendar", "Read the rule"]}
        result = compile_layout(layout, "2100 divided by 400 equals 5.25, which is not a whole number.")
        self.assertEqual([row["text"] for row in result["overlays"]],
                         ["2100 ÷ 400 = 5.25", "Not a whole number"])
        with self.assertRaisesRegex(ValueError, "contradicts"):
            compile_layout(layout, "2100 divided by 400 equals 5.2.")
        with self.assertRaisesRegex(ValueError, "whole-number decision"):
            compile_layout(layout, "20 divided by 4 equals 5. It is not a whole number.")
