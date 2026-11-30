from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock

from researched_story import verify_delivered_brief_gap


class DeliveredOwnerTests(unittest.TestCase):
    def test_only_observed_and_corroborated_brief_gap_returns(self):
        content = {"introduction": {"id": "intro", "explanation": "A question."}, "steps": [],
                   "conclusion": {"id": "conclusion", "explanation": "A result."}}
        source = {"question": "What follows?", "objective": "Explain why."}
        verdict = {"mp4_sha256": "a" * 64, "requirements": {"requirements": [{"id": "why"}]},
                   "timed_findings": [{"beat_id": "beat-1", "requirement_id": "why"}]}
        delivered = [{"beat_id": "beat-1", "asr": "Here is the initial rule.",
                      "observed_pixels": "the initial rule"}]
        decision = {"status": "brief_gap", "finding_number": 1, "step_id": "conclusion",
                    "quote": "Here is the initial rule.", "missing_inference": "Connect the rule to the result."}
        absent = {"status": "absent", "step_id": "", "quote": ""}
        uncertain = {"status": "uncertain", "step_id": "", "quote": ""}
        cases = [([decision, absent], 1), ([decision, uncertain], 0),
                 ([{**decision, "quote": "Here is an invented quote."}], 0)]
        for replies, expected in cases:
            with self.subTest(replies=replies), TemporaryDirectory() as folder:
                call = Mock(side_effect=replies)
                results = verify_delivered_brief_gap(call, Path(folder), source, content, verdict, delivered)
                self.assertEqual(len(results), expected)
                self.assertEqual(call.call_count, len(replies))
