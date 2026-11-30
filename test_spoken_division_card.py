import unittest

from researched_story import compile_layout, compile_visual_sequence, validate_cue_sequence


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

    def test_reveal_does_not_share_the_question_cue(self):
        line = {"id": "line-1", "text": "Try this. 2100 divided by 400 equals 5.25, which is not a whole number."}
        beat = {"id": "beat-1", "utterance_id": "line-1", "phrase": "Try this"}
        draft = {"script": [line], "beats": [beat]}
        layouts = {"beat-1": {"kind": "rule-card", "rows": ["Try this", "Check your answer"]}}
        result = compile_visual_sequence(draft, layouts, timed_arithmetic=True)
        first, answer = result["beats"]
        self.assertEqual(first["overlays"][0]["text"], "2100 ÷ 400 = ?")
        self.assertEqual(answer["overlays"][0]["text"], "2100 ÷ 400 = 5.25")
        self.assertEqual(answer["phrase"], "equals 5.25")
        self.assertEqual(result["script"], [line])
        validate_cue_sequence({"line-1": line}, {row["id"]: row for row in result["beats"]})

    def test_complete_headlines_replace_only_opening_and_payoff(self):
        draft = {
            "script": [{"id": "line-1", "text": "Which century years have a leap day?"},
                       {"id": "line-2", "text": "Consider the century test."},
                       {"id": "line-3", "text": "2100 is not a leap year. Only certain century years qualify."}],
            "beats": [{"id": f"beat-{i}", "utterance_id": f"line-{i}"} for i in range(1, 4)],
        }
        layouts = {row["id"]: {"kind": "rule-card", "rows": ["Partial label", "Another label"]}
                   for row in draft["beats"]}
        baseline = compile_visual_sequence(draft, layouts)
        fixed = compile_visual_sequence(draft, layouts, framing_question=draft["script"][0]["text"])
        self.assertEqual(fixed["beats"][1], baseline["beats"][1])
        opening = fixed["beats"][0]["overlays"]
        self.assertEqual(" ".join(row["text"] for row in opening), draft["script"][0]["text"])
        self.assertTrue(all(row["role"] == "support" and row["at"][0] == .5 for row in opening))
        self.assertEqual(fixed["beats"][2]["overlays"][0]["text"], "2100 is not a leap year.")
        self.assertEqual(fixed["script"], draft["script"])
