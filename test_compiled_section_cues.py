import unittest

from researched_story import number_plan, sections_to_numbered, validate_cue_sequence


class CompiledSectionCueTests(unittest.TestCase):
    def test_repeated_prefix_is_extended_without_changing_speech(self):
        texts = ["Read the wind barb.", "Count the marks.",
                 "The wind is coming from the north at 65 knots. The wind is calm if the station shows a calm symbol."]
        draft = {"sections": [{"text": text, "fact_ids": [], "pause_after_ms": 0,
                               "description": "Follow the current measurement.", "relationship_ids": []}
                              for text in texts]}
        numbered = number_plan(sections_to_numbered(draft))
        self.assertEqual([row["text"] for row in numbered["script"]], texts)
        self.assertEqual(numbered["beats"][1]["phrase"], "Count the marks")
        self.assertEqual(numbered["beats"][2]["phrase"], "The wind is coming")
        validate_cue_sequence({row["id"]: row for row in numbered["script"]},
                              {row["id"]: row for row in numbered["beats"]})
