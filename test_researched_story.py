from argparse import Namespace
import unittest
from unittest.mock import patch

try:
    from researched_story import (EXACT_LAYOUT, NUMBERED_PLAN, TYPED_MARK, bound_story_schema,
                                  check_distinct_visible_beats, check_meter_measurements, compile_layout,
                                  inline_to_numbered, mark_overlay, number_plan, observed_arithmetic, project,
                                  repeated_rendered_panels, sections_to_numbered)
    from briefgen.contracts import validate
except ModuleNotFoundError as error:
    if error.name != "briefgen":
        raise
    project = None


@unittest.skipIf(project is None, "requires the companion brief-generator checkout")
class StoryboardLock(unittest.TestCase):
    def test_each_section_owns_one_visible_state_from_its_start(self):
        draft = {"sections": [{"text": text, "fact_ids": [], "pause_after_ms": 0,
                               "description": "Proof", "relationship_ids": []}
                              for text in ("Look at both.", "Now the result.", "Try this change.")]}
        numbered = sections_to_numbered(draft)
        self.assertEqual([row["phrase"] for row in numbered["beats"]],
                         ["Look at both", "Now the result", "Try this change"])
        self.assertEqual(len(numbered["script"]), len(numbered["beats"]))
    def test_rendered_duplicate_is_bound_to_the_later_visual_cue(self):
        manifest = {"panels": [{"id": "one", "sha256": "same"}, {"id": "two", "sha256": "same"},
                               {"id": "three", "sha256": "different"}]}
        cues = {"cues": [{"id": "one", "seconds": 0}, {"id": "two", "seconds": 3},
                         {"id": "three", "seconds": 6}]}
        self.assertEqual([(x["beat_id"], x["seconds"]) for x in repeated_rendered_panels(manifest, cues)],
                         [("two", 3)])
    def test_a_relabelled_identical_panel_cannot_count_as_a_visible_change(self):
        panel = {"overlays": [{"type": "text", "text": "Stage A"}]}
        with self.assertRaisesRegex(ValueError, "repeats the preceding drawing"):
            check_distinct_visible_beats([{"id": "opening", "panel": panel},
                                          {"id": "change", "panel": {**panel, "instruction": "A change"}}])
    def test_text_cannot_have_the_geometry_of_a_line(self):
        item = {"form": "text", "points": [.2, .4], "label": "Wall", "ink": "ink"}
        validate(TYPED_MARK, item)
        with self.assertRaises(ValueError):
            validate(TYPED_MARK, {**item, "points": [.2, .4, .5, .6]})
        validate(TYPED_MARK, {"form": "line", "points": [.2, .4, .5, .6], "label": "", "ink": "ink"})
    def test_meter_cannot_add_an_uncited_numeric_label(self):
        diagram = {"meters": [{"object": "Reservoir", "readings": [{"display": "12 L"}]}]}
        check_meter_measurements(diagram, {"given": {"proposition": "Reservoir contains 12 L."}})
        with self.assertRaisesRegex(ValueError, "unapproved measurements: 12"):
            check_meter_measurements(diagram, {"given": {"proposition": "Reservoir holds more after filling."}})
    def test_beats_inherit_spoken_line_without_rewriting(self):
        opening = {"phrase": "Look here", "description": "Two objects", "relationship_ids": ["opening"]}
        change = {"phrase": "Notice this", "description": "Evidence", "relationship_ids": ["proof"]}
        final = {"phrase": "Compare again", "description": "Consequence", "relationship_ids": ["result"]}
        lines = [{"text": text, "visual_beats": notes} for text, notes in
                 (("Look here.", [opening]), ("Notice this. Compare again.", [change, final]), ("Try it.", []))]
        result = number_plan(inline_to_numbered({"script": lines}))
        self.assertEqual([row["text"] for row in result["script"]], [line["text"] for line in lines])
        self.assertEqual([beat["utterance_id"] for beat in result["beats"]], ["line-1", "line-2", "line-2"])
    def test_cannot_mix_exact_route_and_freeform_marks(self):
        meters = {"kind": "meters", "meters": [
            {"object": name, "readings": [{"label": "out", "display": value, "focus": True}]}
            for name, value in (("A", "12 kWh"), ("B", "11 kWh"))]}
        validate(EXACT_LAYOUT, meters)
        self.assertEqual(compile_layout(meters)["diagram"]["meters"], meters["meters"])
        with self.assertRaises(ValueError):
            validate(EXACT_LAYOUT, {**meters, "shapes": []})
    def test_writer_binds_claim_and_relationship_ids_to_approved_content(self):
        content = {"facts": [{"id": "literal"}], "visible_relationships": [{"id": "show-it"}]}
        bound = bound_story_schema(NUMBERED_PLAN, content)["properties"]
        self.assertEqual(bound["script"]["items"]["properties"]["fact_ids"]["items"], {"enum": ("literal",)})
        self.assertEqual(bound["beats"]["items"]["properties"]["relationship_ids"]["items"], {"enum": ("show-it",)})
    def test_compact_mark_compiles_without_changing_its_endpoints(self):
        self.assertEqual(mark_overlay("line|.2|.3|.7|.5|accent"),
                         {"type": "segment", "from": [.2, .3], "to": [.7, .5], "ink": "accent"})
        with self.assertRaisesRegex(ValueError, "unrecognized"):
            mark_overlay("arrow somehow")
    def test_visually_transcribed_equations_get_exact_checks(self):
        self.assertEqual([row["correct"] for row in observed_arithmetic("75/100 = 95%; 48÷60 = 80%")],
                         [False, True])
        self.assertTrue(observed_arithmetic("3 / 8 = 37.5%")[0]["correct"])
    def test_projection_does_not_rewrite_and_requires_actual_cue(self):
        request = {"objective": "Compare the visible states.",
                   "delivery": {"duration_kind": "hard", "min_seconds": 25, "max_seconds": 65}}
        content = {"facts": [{"id": "given"}], "visible_relationships": [{"id": "change"}]}
        script = [{"id": "first", "text": "Here are the two states.", "fact_ids": [],
                   "pause_after_ms": 0},
                  {"id": "second", "text": "Now compare the centers.", "fact_ids": ["given"],
                   "pause_after_ms": 200}]
        beats = [{"id": "opening", "utterance_id": "first", "phrase": "Here are",
                  "description": "Two states", "relationship_ids": [], "overlays": []},
                 {"id": "changed", "utterance_id": "second", "phrase": "Now compare",
                  "description": "A visible difference", "relationship_ids": ["change"],
                  "overlays": [{"type": "text", "text": "Changed", "at": [.5, .5]}]}]
        candidate = {"title": "Compare two states", "script": script, "beats": beats, "chapter_two": "second"}
        with patch("storygen.validate_native", side_effect=lambda video: video):
            payload = project(Namespace(voice="heart"), request, content, candidate)
            self.assertEqual([row["text"] for row in payload["script"]], [row["text"] for row in script])
            self.assertEqual(payload["beats"][1]["parent"], "opening")
            self.assertEqual(payload["beats"][1]["cue"]["phrase"], "Now compare")
            self.assertEqual((payload["min_ms"], payload["max_ms"]), (25000, 65000))
            beats[1]["phrase"] = "An unwritten phrase"
            with self.assertRaisesRegex(ValueError, "occur verbatim exactly once"):
                project(Namespace(voice="heart"), request, content, candidate)
