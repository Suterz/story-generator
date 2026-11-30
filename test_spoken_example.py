import unittest

from researched_story import check_spoken_case


class SpokenExampleTests(unittest.TestCase):
    def test_rule_is_not_a_substitute_for_its_worked_example(self):
        example = {"scenario": "Consider the year 2100."}
        with self.assertRaisesRegex(ValueError, "2100"):
            check_spoken_case(example, [{"text": "A century year must be divisible by 400."}])
        check_spoken_case(example, [{"text": "Does the year 2,100 pass the century test?"}])

    def test_explicit_decimal_inputs_and_qualitative_case(self):
        example = {"scenario": "One reading is 7.5 kWh. Another reading is 3 kWh."}
        with self.assertRaisesRegex(ValueError, "7.5"):
            check_spoken_case(example, [{"text": "Compare 75 with 3 kWh."}])
        with self.assertRaisesRegex(ValueError, "−3|-3"):
            check_spoken_case({"scenario": "Start at −3."}, [{"text": "Start at 3."}])
        check_spoken_case({"scenario": "Keep the paper and supports fixed."},
                          [{"text": "Fold one of the two pieces of paper."}])
