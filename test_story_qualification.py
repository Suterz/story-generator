from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    import review_saved_briefs as saved_briefs
    import story_qualification as q
except ModuleNotFoundError as error:
    if error.name != "briefgen":
        raise
    q = None


@unittest.skipIf(q is None, "requires the companion brief-generator checkout")
class SavedBriefQualificationTests(unittest.TestCase):
    def test_saved_gate_requires_the_active_policy_controls_and_repeats(self):
        from briefgen.educational_quality import ACTIVE_MANIFEST

        cases = q.read(ACTIVE_MANIFEST)
        policy = saved_briefs.evaluation_policy("educational", cases)
        model = {"fixture": True}
        config = {"model": model, "review_profile": "educational", "cases_sha256": q.digest(cases),
                  "reviewer_sha256": saved_briefs.reviewer_fingerprint("educational"),
                  "evaluation_policy_sha256": q.digest(policy)}
        score = {"passed": True, "config_sha256": q.digest(config), "failures": [], "cases": {},
                 "evaluation_policy": policy["schema_version"]}
        for kind in ("accepted", "flawed"):
            for topic in cases[kind]:
                expected = saved_briefs.expected_decision(policy, kind, topic)
                row = {"expected": expected, "decision": expected, "errors": 0}
                if kind == "flawed":
                    row["defect_named"] = True
                if topic in cases["flawed"]:
                    row["repeat_decision"] = expected
                if expected == "repair":
                    row.update(repair_passed=True, repeat_repair_passed=True)
                score["cases"][f"{topic}-{kind}"] = row
        self.assertEqual(len(score["cases"]), 33)
        self.assertEqual(sum("repeat_decision" in r for r in score["cases"].values()), 8)
        with TemporaryDirectory() as directory:
            root = Path(directory)
            q.save(root / "config.json", config)
            q.save(root / "gate.json", score)
            self.assertEqual(saved_briefs.check_gate(root, cases, model), score)
            with self.assertRaises(ValueError):
                saved_briefs.check_gate(root, cases, {"fixture": "other"})
            subset = deepcopy(cases)
            subset["accepted"].pop("02")
            with self.assertRaisesRegex(ValueError, "active"):
                saved_briefs.check_gate(root, subset, model)
            for damage in ("incomplete", "repeat", "miss", "copy", "diagnostic"):
                broken = deepcopy(score)
                results = broken["cases"]
                if damage == "incomplete":
                    del results["02-flawed"]
                elif damage == "repeat":
                    del results["16-accepted"]["repeat_decision"]
                elif damage == "miss":
                    results["05-flawed"]["decision"] = "accept"
                elif damage == "copy":
                    results["28-flawed"]["repeat_repair_passed"] = False
                else:
                    broken["qualification_credit"] = 0
                q.save(root / "gate.json", broken)
                with self.assertRaises(ValueError):
                    saved_briefs.check_gate(root, cases, model)

    def test_repaired_brief_gets_a_fresh_review_and_intake(self):
        original = {"request": {}, "evidence": {}, "assignment": {},
                    "brief": {"content": {"answer": "Original"}}}
        repaired = {**original, "brief": {"content": {"answer": "Revised"}}}
        qualification = {"bundle_sha256": q.digest(original), "skills": {"prose": "qualified"}}

        def review(_out, _call, _request, _assignment, _pack, brief, label, *, profile):
            self.assertEqual(profile, "scoped")
            self.assertEqual(brief, original["brief"] if label == "first" else repaired["brief"])
            findings = [{"observation": "Incomplete answer"}] if label == "first" else []
            return {"decision": "reject" if findings else "accept", "findings": findings,
                    "skills": qualification["skills"]}

        def repair(out, call, request, assignment, findings, *, previous, candidate_reviewer,
                   frozen_research):
            self.assertEqual(previous, original)
            self.assertTrue(frozen_research)
            self.assertEqual(q.claim(out / "repair-ledger.sqlite3", str(out.resolve()), "revise", 1), 1)
            self.assertEqual(candidate_reviewer(out, call, {}, repaired["brief"], "02"), [])
            return repaired

        with TemporaryDirectory() as folder:
            source, out = Path(folder) / "source", Path(folder) / "run"
            (source / "retrieval").mkdir(parents=True)
            out.mkdir()
            q.save(source / "bundle.json", original)
            with patch.multiple(saved_briefs, check_brief=lambda *a, **k: None,
                                verify_snapshots=lambda *a: None, review_bundle=review,
                                build_ledger=lambda bundle, _out: {"findings": [], "bundle": bundle}), \
                    patch.object(saved_briefs.semantic, "run", side_effect=repair), \
                    patch.object(saved_briefs, "intake") as intake:
                call = type("Call", (), {"identity": {"model": "test"}})()
                result = saved_briefs.review_topic(out, call, source, qualification, "example", profile="scoped")
                self.assertEqual(intake.call_args.args[2]["bundle"], repaired)
            self.assertEqual(result["first_pass"], "reject")
            self.assertEqual(result["status"], "accepted")
            self.assertTrue(result["repaired"])
            self.assertEqual(len(result["repair_history"]), 1)
            self.assertEqual(q.story_budget(out, out / "story", q.digest(repaired)), result["repair_budget"])
            self.assertEqual(saved_briefs.review_topic(out, call, source, qualification, "example",
                                                      profile="scoped"), result)
            Path(result["repair_budget"]["ledger"]).unlink()
            with self.assertRaisesRegex(ValueError, "prior tickets"):
                saved_briefs.review_topic(out, call, source, qualification, "example", profile="scoped")
            self.assertEqual(q.read(out / "original.json"), original)
            self.assertEqual(q.read(out / "bundle.json"), repaired)


@unittest.skipIf(q is None, "requires the companion brief-generator checkout")
class StoryQualificationTests(unittest.TestCase):
    def setUp(self):
        self.ledger = {
            "facts": {"f1": {"id": "f1", "proposition": "The doorway is 90 centimetres wide.",
                             "scope": "The measured doorway.", "evidence_ids": ["d1"]}},
            "example": None, "transfer": None, "derivations": [], "calculations": {},
            "relationships": {"vr1": {"id": "vr1", "description": "The width is visible.",
                                      "fact_ids": ["f1"]}},
            "content": {"visible_relationships": [{"id": "vr1", "description": "The width is visible.",
                                                    "fact_ids": ["f1"]}],
                        "introduction": {"id": "intro", "explanation": "The doorway is measured.",
                                         "fact_ids": ["f1"]},
                        "steps": [],
                        "conclusion": {"id": "end", "explanation": "The width is 90 centimetres.",
                                       "fact_ids": ["f1"]},
                        "terms": [], "example": None, "transfer": None},
            "evidence": {"d1": "The doorway is 90 centimetres wide."},
            "origins": {"d1": "The doorway is 90 centimetres wide."},
        }
        self.script = [
            {"id": "u1", "text": "Look at the doorway from above and find the opening in the wall.",
             "fact_ids": ["f1"], "pause_after_ms": 0},
            {"id": "u2", "text": "The plan marks the opening at ninety centimetres across, which is the width.",
             "fact_ids": ["f1"], "pause_after_ms": 0},
            {"id": "u3", "text": "Use that same width when you compare the doorway with its frame.",
             "fact_ids": ["f1"], "pause_after_ms": 0},
        ]
        self.narration = {"title": "Read the width", "voice_direction": "clear", "script": self.script}
        self.cues = {"beats": [
            {"id": "b1", "utterance_id": "u1", "phrase": "Look at the doorway",
             "description": "Outline the opening in the plan.", "relationship_ids": ["vr1"],
             "visual_kind": "shapes"},
            {"id": "b2", "utterance_id": "u2", "phrase": "The plan marks",
             "description": "Label the ninety centimetre width.", "relationship_ids": ["vr1"],
             "visual_kind": "shapes"},
            {"id": "b3", "utterance_id": "u3", "phrase": "Use that same width",
             "description": "Compare the opening with the frame.", "relationship_ids": ["vr1"],
             "visual_kind": "shapes"},
        ]}

    def test_duration_budget_is_derived_from_rate_not_a_fixed_word_cap(self):
        benchmark = q.parser().parse_args(["benchmark", "--cases", "cases.json",
                                           "--root", ".", "--out", "run"])
        self.assertEqual((benchmark.min_seconds, benchmark.max_seconds), (35, 75))
        short = q.duration_budget({}, 150, benchmark.min_seconds, benchmark.max_seconds)
        self.assertEqual(short["words_without_pauses"], [88, 187])
        self.assertFalse(short["clamped"])
        long = q.duration_budget({}, 120)
        self.assertEqual((long["min_seconds"], long["max_seconds"]), (30, 300))
        self.assertEqual(long["words_without_pauses"], [60, 600])
        self.assertGreater(q.cue_limit(long), q.cue_limit(short))

    def test_duration_check_uses_the_same_path_at_both_endpoints(self):
        for words, expected_seconds in ((75, 30), (750, 300)):
            with self.subTest(seconds=expected_seconds):
                narration = {**self.narration, "script": [
                    {**row, "text": " ".join(["word"] * (words // 3))}
                    for row in self.script]}
                budget = q.duration_budget({}, 150)
                findings, metrics = q.check_narration(narration, self.ledger, budget)
                self.assertEqual(findings, [])
                self.assertEqual(metrics["estimated_seconds"], expected_seconds)
                if expected_seconds == 300:
                    narration["script"][0]["pause_after_ms"] = 500
                    findings, _ = q.check_narration(narration, self.ledger, budget)
                    self.assertIn("over", findings[0]["observation"])

    def test_estimate_counts_words_and_authored_pauses(self):
        seconds, words = q.estimate_duration(self.script, 150)
        self.assertGreater(seconds, 0)
        self.assertEqual(words, sum(len(row["text"].split()) for row in self.script))

    def test_quotes_must_be_exact(self):
        self.assertTrue(q.quote_in("The plan marks the opening", self.script[1]["text"]))
        self.assertFalse(q.quote_in("the plan reveals the opening", self.script[1]["text"]))
        self.assertFalse(q.quote_in("Look ... doorway", self.script[0]["text"]))

    def test_invented_numeral_is_a_deterministic_defect(self):
        broken = {"title": "x", "voice_direction": "clear", "script": [
            {**self.script[0], "text": "The doorway is 120 centimetres wide. " + self.script[0]["text"]},
            *self.script[1:]]}
        findings, _ = q.check_narration(broken, self.ledger, {
            "min_seconds": 5, "max_seconds": 300, "speaking_rate_wpm": 150})
        self.assertTrue(any("120" in row["observation"] for row in findings))

    def test_example_numbers_are_allowed_only_with_a_supporting_fact(self):
        ledger = {**self.ledger, "example": {
            "origin": ["d1"], "scenario": "A 90 centimetre door.", "assumptions": "",
            "result": "The opening is 90 centimetres.", "limits": "", "steps": []}}
        self.assertIn("90", q.allowed_numbers(ledger, ["f1"]))
        self.assertNotIn("120", q.allowed_numbers(ledger, ["f1"]))

    def test_derivation_numbers_require_a_cited_derivation(self):
        ledger = {**self.ledger,
                  "calculations": {"calc-1": {"id": "calc-1", "expression": "444/495",
                                              "result": "89.7%", "operands": ["d1"]}},
                  "facts": {"f1": {**self.ledger["facts"]["f1"], "evidence_ids": ["d1"]}}}
        self.assertNotIn("444", q.allowed_numbers(ledger, ["f1"]))
        self.assertNotIn("89.7", q.allowed_numbers(ledger, ["f1"]))
        ledger["facts"]["f1"]["evidence_ids"] = ["calc-1"]
        self.assertIn("444", q.allowed_numbers(ledger, ["f1"]))
        self.assertIn("89.7", q.allowed_numbers(ledger, ["f1"]))

    def test_cue_coverage_and_unique_phrase_are_enforced(self):
        findings, metrics = q.check_cues(self.cues, self.narration, self.ledger, {"max_seconds": 75})
        self.assertEqual(findings, [])
        self.assertEqual(metrics["covered_relationships"], ["vr1"])
        broken = {"beats": self.cues["beats"][:2]}
        with self.assertRaises(ValueError):
            q.check_cues(broken, self.narration, self.ledger, {"max_seconds": 75})
    def test_fact_review_requires_exact_quotes_and_no_widened_citations(self):
        claims = [{"utterance_id": row["id"], "quote": row["text"], "fact_ids": ["f1"],
                   "verdict": "supported", "basis": "The fact states the width."}
                  for row in self.script]
        review = {"claims": claims, "findings": []}
        checked = q.check_fact_review(review, self.narration, self.ledger)
        self.assertEqual(checked["status"], "accept")
        widened = q_safe_copy(review)
        widened["claims"][0]["fact_ids"] = ["f1", "f2"]
        with self.assertRaisesRegex(ValueError, "widens"):
            q.check_fact_review(widened, self.narration, self.ledger)

    def test_prose_coverage_needs_every_dimension_and_exact_quotes(self):
        coverage = []
        for name in q.COVERAGE_NAMES:
            coverage.append({"requirement": name,
                             "status": "not_applicable" if name in {"example", "comparison", "assumptions", "transfer"}
                             else "covered",
                             "quote": self.script[0]["text"] if name not in {"example", "comparison", "assumptions", "transfer"} else "",
                             "basis": "Reviewed."})
        claims = [{"location": f"script/{row['id']}", "quote": row["text"],
                   "verdict": "clear", "basis": "Reviewed."} for row in self.script]
        review = {"coverage": coverage, "claims": claims, "findings": []}
        checked = q.check_prose_review(review, self.narration, self.ledger, {
            "min_seconds": 1, "max_seconds": 300}, 5)
        self.assertEqual(checked["status"], "accept")
        missing = q_safe_copy(review)
        missing["coverage"] = missing["coverage"][:-1]
        with self.assertRaisesRegex(ValueError, "every required dimension"):
            q.check_prose_review(missing, self.narration, self.ledger, {
                "min_seconds": 1, "max_seconds": 300}, 5)
        skipped = q_safe_copy(review)
        skipped["claims"] = skipped["claims"][:-1]
        with self.assertRaisesRegex(ValueError, "every utterance"):
            q.check_prose_review(skipped, self.narration, self.ledger, {
                "min_seconds": 1, "max_seconds": 300}, 5)
        partial = q_safe_copy(review)
        partial["coverage"][1].update(status="partial", quote="")
        partial["findings"] = [{"kind": "omitted", "location": f"script/{self.script[0]['id']}",
                                "quote": self.script[0]["text"], "observation": "A step is missing.",
                                "correction": "Add the missing step.", "fact_ids": []}]
        checked = q.check_prose_review(partial, self.narration, self.ledger, {
            "min_seconds": 1, "max_seconds": 300}, 5)
        self.assertEqual(checked["status"], "reject")

    def test_cue_review_checks_every_beat_and_relationship(self):
        checks = [{"beat_id": row["id"], "cue_quote": row["phrase"],
                   "description_quote": row["description"], "relationship_ids": ["vr1"],
                   "verdict": "supported", "basis": "The description establishes it."}
                  for row in self.cues["beats"]]
        review = {"checks": checks,
                  "coverage": [{"relationship_id": "vr1", "beat_ids": ["b1", "b2", "b3"],
                                "status": "covered", "basis": "All beats carry it."}],
                  "findings": []}
        checked = q.check_cue_review(review, self.cues, self.narration, self.ledger)
        self.assertEqual(checked["status"], "accept")
        broken = q_safe_copy(review)
        broken["checks"] = broken["checks"][:-1]
        with self.assertRaises(ValueError):
            q.check_cue_review(broken, self.cues, self.narration, self.ledger)

    def test_repair_diagnosis_names_the_component(self):
        self.assertEqual(q._diagnose([{"owner": "cues"}]), "cues")
        self.assertEqual(q._diagnose([{"owner": "narration"}]), "narration")
        self.assertEqual(q._diagnose([{"owner": "narration"}, {"owner": "cues"}]), "narration+cues")

    def test_review_contract_failure_gets_one_corrected_call(self):
        seen = []

        class Fake:
            def __call__(self, name, skill, packet, schema, tokens):
                seen.append((name, packet))
                return {"ok": True}

        def checker(_value):
            if len(seen) == 1:
                raise ValueError("claim quote is not an exact substring")
            return {"status": "accept"}

        with TemporaryDirectory() as directory:
            result, used = q.review_call(Fake(), Path(directory), "review-test", Path("skill.md"),
                                         {"script": []}, {}, 100, checker)
        self.assertEqual(result, {"status": "accept"})
        self.assertEqual(used, "review-test-contract")
        self.assertIn("contract_corrections", seen[1][1])

    def test_audit_recomputes_duration_and_cues(self):
        story = {**self.narration, "beats": self.cues["beats"],
                 "duration": {"min_seconds": 1, "max_seconds": 300, "speaking_rate_wpm": 150}}
        findings, metrics = q.audit_checks(story, self.ledger, story["duration"])
        self.assertEqual(findings, [])
        broken = q_safe_copy(story)
        broken["script"][0]["text"] += " The doorway is 120 centimetres wide."
        findings, _ = q.audit_checks(broken, self.ledger, story["duration"])
        self.assertTrue(any("120" in row["observation"] for row in findings))

    def test_audit_finding_quote_must_be_exact(self):
        story = {**self.narration, "beats": self.cues["beats"],
                 "duration": {"min_seconds": 1, "max_seconds": 300, "speaking_rate_wpm": 150}}
        accepted = q.check_audit({"verdict": "accept", "findings": []}, story, self.ledger)
        self.assertEqual(accepted["verdict"], "accept")
        with self.assertRaisesRegex(ValueError, "not exact"):
            q.check_audit({"verdict": "reject", "findings": [{
                "kind": "fidelity", "location": "script/u1",
                "quote": "The doorway is 200 centimetres wide.",
                "observation": "Wrong width.", "consequence": "Misleading."}]},
                story, self.ledger)

    def test_review_contract_failure_is_bounded(self):
        seen = []

        class Fake:
            def __call__(self, name, skill, packet, schema, tokens):
                seen.append(name)
                return {"ok": True}

        def checker(_value):
            raise ValueError("still not exact")

        with TemporaryDirectory() as directory, self.assertRaises(q.ReviewError):
            q.review_call(Fake(), Path(directory), "review-test", Path("skill.md"),
                          {"script": []}, {}, 100, checker)
        self.assertEqual(seen, ["review-test", "review-test-contract"])

    def test_zero_relationship_brief_still_audits_its_beats(self):
        ledger = {**self.ledger, "relationships": {},
                  "content": {"visible_relationships": []}}
        cues = {"beats": [{**row, "relationship_ids": []} for row in self.cues["beats"]]}
        findings, metrics = q.check_cues(cues, self.narration, ledger, {"max_seconds": 75})
        self.assertEqual(findings, [])
        checks = [{"beat_id": row["id"], "cue_quote": row["phrase"],
                   "description_quote": row["description"], "relationship_ids": [],
                   "verdict": "supported", "basis": "The description matches the narration."}
                  for row in cues["beats"]]
        review = {"checks": checks, "coverage": [], "findings": []}
        checked = q.check_cue_review(review, cues, self.narration, ledger)
        self.assertEqual(checked["status"], "accept")


def q_safe_copy(value):
    import json
    return json.loads(json.dumps(value))


if __name__ == "__main__":
    unittest.main()
