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
