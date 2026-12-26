from copy import deepcopy
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    import story_qualification as q
    from briefgen.repair_budget import ENVIRONMENT_KEY, bind_budget, ticket_history
    from briefgen.review_bundle import evaluate
    from researched_story import Stop, evidence_packet, split_brief_intake
    from scripts.research_benchmark import make_bundle
except ModuleNotFoundError as error:
    if error.name not in {"briefgen", "briefgen.review_bundle", "scripts.research_benchmark"}:
        raise
    q = None


LOCATION = "conclusion[0]"
READING = "At noon the gauge showed 12 mm of rain."


@unittest.skipIf(q is None, "requires the companion statement citation reader")
class StatementEvidenceTests(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name) / "gauge"
        self.original = make_bundle(self.folder, (
            "gauge", "citation", "How much rain was recorded at noon?",
            "Observers checked the gauge. A reading was logged at noon.",
            "Record 85. " + READING, READING, "Separate record."), False)
        self.original["brief"]["content"]["facts"][1]["proposition"] = "A reading was logged at noon."
        action = {"location": LOCATION, "grounds": [], "reason": "The signed record specifies the reading.",
                  "add_evidence": [{"source": "s2", "quote": "12 mm of rain"}]}
        answer = json.dumps({"basis": "The reading needs the record.", "findings": [action], "unresolved": []})
        _, self.bundle = evaluate(self.original, self.folder / "retrieval", q.digest(self.original),
                                  answer, execution=True)
        self.ledger = q.build_ledger(self.bundle, self.folder)
        self.narration = {"title": "The rain gauge", "voice_direction": "clear", "script": [
            {"id": f"u{i+1}", "text": text, "pause_after_ms": 0,
             "fact_ids": [f"f{i+1}"] if i < 2 else [], "claim_locations": [LOCATION] if i == 2 else []}
            for i, text in enumerate(("Observers checked the gauge.", "A reading was logged at noon.", READING))]}
        self.duration = {"min_seconds": 1, "max_seconds": 75, "speaking_rate_wpm": 150}

    def test_calculation_keeps_its_relation_in_spoken_review_and_text(self):
        content = self.original["brief"]["content"]
        content["derivations"] = [
            {"id": "c1", "expression": "2^(1/2)", "result": "≈1.414", "operands": ["s1"]},
            {"id": "c2", "expression": "2+3", "result": "5", "operands": ["s1"]},
        ]
        ledger = q.build_ledger(self.original, self.folder)
        evidence = q.fact_review_packet(ledger, self.narration)["evidence_index"]
        for key, line in (("c1", "2^(1/2) ≈ 1.414"), ("c2", "2+3 = 5")):
            self.assertEqual(ledger["origins"][key], line)
            self.assertEqual(evidence[key]["quote"], line)
            self.assertIn(line, q.brief_text(ledger).splitlines())
        self.assertEqual(q.story_ledger(ledger)["derivations"], content["derivations"])
        content["derivations"][0]["expression"] = "2^1/2"
        with self.assertRaisesRegex(ValueError, "single power"):
            q.build_ledger(self.original, self.folder)

    def test_native_and_local_citations_preserve_the_callers_status(self):
        for original in (self.original, self.bundle):
            packets = {}
            for status in ("approved", "hypothetical", "lead", "uncertain"):
                b = deepcopy(original)
                caller = {"id": "given", "text": READING, "status": status}
                eligible = status in ("approved", "hypothetical")
                request, pack, brief = b["request"], b["evidence"], b["brief"]
                request.update(material=[caller])
                pack.update(request_sha256=q.digest(request), material=[caller])
                brief.update(request_sha256=q.digest(request), evidence_sha256=q.digest(pack))
                brief["content"]["facts"][0]["evidence_ids"] = ["given"]
                if "claim_citations" in b:
                    b["claim_citations"]["brief_sha256"] = q.digest(brief)
                if not eligible:
                    with self.assertRaisesRegex(ValueError, "unsupported evidence"):
                        q.build_ledger(b, self.folder)
                    brief["content"]["facts"][0]["evidence_ids"] = ["s1"]
                    if "claim_citations" in b:
                        b["claim_citations"]["brief_sha256"] = q.digest(brief)
                ledger = q.build_ledger(b, self.folder)
                packet = q.fact_review_packet(ledger, self.narration)
                self.assertEqual(packet["request"]["material"], [caller])
                self.assertEqual(packet["brief"], brief["content"])
                self.assertNotIn("given", packet["evidence_index"])
                self.assertEqual("given" in ledger["origins"], eligible)
                self.assertEqual(q.story_ledger(ledger).get("material", []), [caller] if eligible else [])
                packets[status] = packet
            self.assertNotEqual(packets["approved"], packets["hypothetical"])
            for packet in packets.values():
                packet.pop("request")
            self.assertEqual(packets["approved"], packets["hypothetical"])

    def test_native_story_views_retain_complete_passages_without_granting_extra_citations(self):
        text = "This gauge logs a reading each hour. " * 15 + READING
        folder = self.folder.parent / "hourly"
        b = make_bundle(folder, ("hourly", "citation", "How much rain fell?", "The observer recorded the rain.",
                                 text, READING, "Record."), False)
        ledger = q.build_ledger(b, folder)
        state = {"intake": {"answer": READING}}
        for packet in (q.narration_packet(ledger, state, self.duration, []),
                       q.fact_review_packet(ledger, self.narration),
                       q.prose_review_packet(ledger, self.narration, state, self.duration, 8, 20),
                       q.cue_review_packet(ledger, self.narration, {"beats": []}, self.duration)):
            self.assertEqual(packet["evidence_index"]["s2"]["quote"], text)
            self.assertEqual(packet["brief"], b["brief"]["content"])
            self.assertEqual(packet["request"], b["request"])
            self.assertNotIn("claim_support", packet)
            self.assertNotIn("relationships", packet)
            self.assertEqual(packet["brief"]["facts"][1]["evidence_ids"], ["s1"])
        self.assertNotIn("12", q.allowed_numbers(ledger, ["f1"]))

    def test_split_fact_intake_keeps_hypothetical_operands_and_their_evidence_boundary(self):
        b = self.original
        request, pack, brief = b["request"], b["evidence"], b["brief"]
        item = {"id": "given", "text": "Assume 2 equal readings.", "status": "hypothetical"}
        request["material"] = [item, {"id": "lead", "text": "Try a different card.", "status": "lead"}]
        pack.update(request_sha256=q.digest(request), material=request["material"])
        brief.update(request_sha256=q.digest(request), evidence_sha256=q.digest(pack))
        content = brief["content"]
        content["derivations"] = [
            {"id": "c", "expression": "2*12", "result": "24", "operands": ["given", "s2"]}]
        content["facts"][1].update(proposition="Two such readings would add to 24 mm.", evidence_ids=["c"])
        content.update(
            terms=[{"term": "gauge", "first_step": "step-1", "definition": "A measuring instrument.",
                    "fact_ids": ["f1"]}],
            visible_relationships=[{"id": "scale", "description": "The gauge has a scale.", "fact_ids": ["f1"]}],
            example={"scenario": "Read a gauge.", "assumptions": "Read at noon.", "steps": ["step-1"],
                     "result": "A measurement is recorded.", "limits": "Only this time.", "origin": ["s1"]},
            transfer={"question": "How would the next day's log help?", "answer": "Compare both observations.",
                      "reasoning": "They refer to the same gauge.", "fact_ids": ["f1"]})
        seen = {}

        def call(name, skill, packet, schema, limit):
            seen[name] = packet
            if name == "story-facts-v9":
                return {k: {"status": "supported", "basis": "Fixture."} for k in packet["facts"]}
            if name == "story-teaching-v9":
                return {"answer": READING, "gap": None}
            return {"status": "complete", "reason": "Fixture."}

        for bundle in (b, {k: v for k, v in b.items() if k != "workflow"}):
            seen.clear()
            split_brief_intake(call, evidence_packet(bundle), {})
            packet = seen["story-facts-v9"]
            self.assertEqual(set(packet["cited_evidence"]), {"s1", "c"})
            self.assertEqual(packet["calculation_inputs"], {"given": item, "s2": "Record 85. " + READING})
            self.assertEqual(packet["facts"]["f2"]["cites"], ["c"])
        content["derivations"][0]["operands"] = ["lead", "s2"]
        with self.assertRaisesRegex(ValueError, "unsupported derivation"):
            evidence_packet(b)

    def test_statement_support_is_available_only_on_the_bound_claim(self):
        ledger = self.ledger
        original = q.build_ledger(self.original, self.folder)
        self.assertEqual(ledger["citations"], original["citations"])
        self.assertEqual(ledger["facts"], original["facts"])
        self.assertNotIn("claim_support", original)
        self.assertEqual(ledger["claim_support"][LOCATION]["text"], READING)
        self.assertEqual(ledger["claim_support"][LOCATION]["added_sources"], ["s2"])
        state = {"intake": {"answer": READING}}
        for packet in (q.narration_packet(ledger, state, self.duration, []),
                       q.fact_review_packet(ledger, self.narration),
                       q.prose_review_packet(ledger, self.narration, state, self.duration, 8, 20),
                       q.cue_review_packet(ledger, self.narration, {"beats": []}, self.duration)):
            self.assertEqual(packet["brief"], self.bundle["brief"]["content"])
            self.assertEqual(packet["claim_support"], ledger["claim_support"])
            self.assertEqual({k: v["quote"] for k, v in packet["evidence_index"].items()}, ledger["evidence"])
        self.assertEqual(q.check_narration(self.narration, ledger, self.duration)[0], [])
        self.assertNotIn("12", q.allowed_numbers(ledger, ["f2"]))
        self.assertIn("12", q.allowed_numbers(ledger, [], [LOCATION]))
        self.assertNotIn("85", q.allowed_numbers(ledger, [], [LOCATION]))
        del self.narration["script"][2]["claim_locations"]
        with self.assertRaises(ValueError):
            q.check_narration(self.narration, ledger, self.duration)
        self.narration["script"][2]["claim_locations"] = []
        self.assertEqual(q.check_narration(self.narration, ledger, self.duration)[0][0]["kind"], "numeric")
        self.narration["script"][2]["claim_locations"] = ["steps/0[0]"]
        with self.assertRaises(ValueError):
            q.check_narration(self.narration, ledger, self.duration)

    def test_spoken_judgment_cannot_supply_a_missing_reference(self):
        claims = [{"utterance_id": row["id"], "quote": row["text"], "fact_ids": row["fact_ids"],
                   "claim_locations": row["claim_locations"], "verdict": "supported",
                   "basis": "The corresponding record supplies this statement."}
                  for row in self.narration["script"]]
        verdict = {"claims": claims, "findings": []}
        self.assertEqual(q.check_fact_review(verdict, self.narration, self.ledger)["status"], "accept")
        omitted = deepcopy(verdict)
        omitted["claims"][2]["claim_locations"] = []
        with self.assertRaisesRegex(ValueError, "omitted a statement"):
            q.check_fact_review(omitted, self.narration, self.ledger)
        self.narration["script"][2]["claim_locations"] = []
        with self.assertRaisesRegex(ValueError, "widens"):
            q.check_fact_review(verdict, self.narration, self.ledger)
        claims[2].update(claim_locations=[], verdict="unsupported", basis="Missing signed record.")
        notice = {"kind": "missing_citation", "location": "script/u3", "quote": READING,
                  "observation": "The reading is in the second record.", "correction": "Cite the reading.",
                  "fact_ids": [], "claim_locations": [LOCATION]}
        verdict["findings"].append(notice)
        result = q.check_fact_review(verdict, self.narration, self.ledger)
        self.assertEqual(result["status"], "reject")
        self.assertEqual(result["findings"], [notice])
        notice["claim_locations"] = []
        with self.assertRaisesRegex(ValueError, "already cites"):
            q.check_fact_review(verdict, self.narration, self.ledger)

    def test_example_and_transfer_do_not_grant_an_extra_source_to_their_supporting_fact(self):
        b = self.original
        b["brief"]["content"].update(
            example={"origin": ["s1"], "steps": ["step-1"], "scenario": "Suppose there are 3 observers.",
                     "assumptions": "Use the noon reading.", "result": READING, "limits": "Only at noon."},
            transfer={"fact_ids": ["f1"], "question": "Which value should 2 people copy into their logs?",
                      "answer": READING, "reasoning": "Each uses the observation for the given time."})
        locations = ("example/result[0]", "transfer/answer[0]")
        actions = [{"location": loc, "grounds": [], "reason": "The record gives the noon reading.",
                    "add_evidence": [{"source": "s2", "quote": "12 mm of rain"}]} for loc in locations]
        answer = json.dumps({"basis": "Both readings use the record.", "findings": actions, "unresolved": []})
        _, copy = evaluate(b, self.folder / "retrieval", q.digest(b), answer, execution=True)
        ledger = q.build_ledger(copy, self.folder)
        self.assertEqual(q.allowed_numbers(ledger, ["f1"]), {"2", "3"})
        for loc in locations:
            self.assertEqual(q.allowed_numbers(ledger, [], [loc]), {"12"})

    def test_stale_and_mislabeled_bundles_fail_before_use(self):
        with self.assertRaises(Stop):
            evidence_packet(self.bundle)
        self.assertIn("content", evidence_packet(self.original))
        for field in ("schema", "target", "revision", "sources"):
            bad = deepcopy(self.bundle)
            link = bad["claim_citations"]["records"][LOCATION]
            if field == "schema":
                bad["schema_version"] = "BriefBundle/1"
            elif field == "target":
                link["target_sha256"] = "0" * 64
            elif field == "revision":
                bad["brief"]["revision"] += 1
            else:
                link["sources"] = ["missing"]
            with self.assertRaises(ValueError):
                q.build_ledger(bad, self.folder)
        next((self.folder / "retrieval").glob("*.raw")).write_bytes(b"modified")
        with self.assertRaisesRegex(ValueError, "snapshot"):
            q.build_ledger(self.bundle, self.folder)

    def test_audit_detects_an_omitted_or_changed_statement_ledger(self):
        saved = deepcopy(q.story_ledger(self.ledger))
        story = {**self.narration, "beats": [], "bundle_sha256": self.ledger["bundle_sha256"],
                 "brief_sha256": self.ledger["brief_sha256"], "schema_version": "StoryCues/2", "ledger": saved}
        pin = story["story_sha256"] = q.digest(story)

        def errors():
            findings, _ = q.audit_checks(story, self.ledger, self.duration, final=True, expected_sha256=pin)
            return [row for row in findings if row["location"] == "ledger"]

        self.assertFalse(errors())
        saved["claim_support"][LOCATION]["added_sources"] = ["s1"]
        self.assertTrue(errors())
        del story["ledger"]
        self.assertTrue(errors())

    def test_qualification_retains_the_statement_in_the_accepted_artifact(self):
        # Exercise the real intake, output and independent audit with fixed, schema-checked replies.
        q.save(self.folder / "bundle.json", self.bundle)
        out = self.folder.parent / "out"
        args = q.parser().parse_args(["qualify", str(self.folder), "--out", str(out),
                                      "--speaking-rate", "30", "--min-seconds", "30", "--max-seconds", "75",
                                      "--repair-rounds", "0"])
        script = self.narration["script"]
        beats = [{"id": f"b{i}", "utterance_id": row["id"], "phrase": " ".join(row["text"].split()[:2]),
                  "description": "Show the gauge.", "relationship_ids": [], "visual_kind": "shapes"}
                 for i, row in enumerate(script, 1)]
        replies = {
            "intake-answer": {"answer": READING, "gap": None},
            "intake-complete": {"status": "complete", "reason": "The noon reading answers the question."},
            "author-narration-01": self.narration, "author-cues-01": {"beats": beats},
            "review-facts-01": {"claims": [
                {"utterance_id": r["id"], "quote": r["text"], "fact_ids": r["fact_ids"],
                 "claim_locations": r["claim_locations"], "verdict": "supported", "basis": "Recorded."}
                for r in script], "findings": []},
            "review-prose-01": {"coverage": [
                {"requirement": name, "status": "covered" if name == "conclusion" else "not_applicable",
                 "quote": READING, "basis": "Checked."} for name in q.COVERAGE_NAMES], "claims": [
                {"location": f"script/{r['id']}", "quote": r["text"], "verdict": "clear", "basis": "Clear."}
                for r in script], "findings": []},
            "review-cues-01": {"checks": [
                {"beat_id": b["id"], "cue_quote": b["phrase"], "description_quote": b["description"],
                 "relationship_ids": [], "verdict": "supported", "basis": "Matches."}
                for b in beats], "coverage": [], "findings": []},
        }

        def call(name, skill, packet, schema, tokens):
            if not name.startswith("intake-"):
                self.assertEqual(packet["claim_support"], self.ledger["claim_support"])
                self.assertEqual(packet["brief"], self.ledger["content"])
                self.assertNotIn("relationships", packet)
            return q.validate(schema, replies.pop(name))

        call.identity = {"fixture": True}
        result = q.run_topic(call, args, self.folder, out, "gauge")
        self.assertFalse(replies)
        self.assertEqual(result["status"], "accepted", result)
        self.assertFalse(result["delivery_authorized"])
        story = q.read(out / "final.json")
        self.assertEqual(story["ledger"]["claim_support"], self.ledger["claim_support"])
        self.assertEqual(story["script"][2]["claim_locations"], [LOCATION])
        self.assertEqual(story["schema_version"], "StoryCues/2")
        self.assertEqual(q.run_topic(call, args, self.folder, out, "gauge"), result)

        def findings():
            return q.audit_checks(story, self.ledger, story["duration"], final=True,
                                  expected_sha256=result["final_sha256"])[0]

        self.assertFalse(findings())
        story["script"][2]["claim_locations"] = []
        self.assertEqual({r["kind"] for r in findings()}, {"fidelity", "numeric"})
        q.save(out / "final.json", story)
        with self.assertRaisesRegex(ValueError, "no longer matches"):
            q.run_topic(call, args, self.folder, out, "gauge")
        self.assertEqual(q.read(out / "terminal-outcome.json"), result)

    def test_schemas_do_not_leak_between_versions(self):
        schema = q.bound_narration_schema(self.ledger["facts"], self.ledger["claim_support"])
        q.validate(schema, self.narration)
        self.assertIn("claim_locations", q.fact_review_schema(self.ledger)["properties"]["claims"]["items"]["required"])
        self.assertNotIn("claim_locations", q.FACT_CLAIM["properties"])
        self.assertNotIn("claim_locations", q.UTTERANCE["properties"])
        self.assertNotIn("claim_locations", q.REVIEW_FINDING["properties"])
        self.assertEqual(q.fact_review_schema(q.build_ledger(self.original, self.folder)), q.FACT_REVIEW)

    def short_story(self, out):
        q.save(self.folder / "bundle.json", self.bundle)
        args = q.parser().parse_args(["qualify", str(self.folder), "--out", str(out)])
        names = []

        def call(name, *_):
            names.append(name)
            return {"intake-answer": {"answer": READING, "gap": None},
                    "intake-complete": {"status": "complete", "reason": "The reading is present."}
                    }.get(name, self.narration)

        call.identity = {"fixture": True}
        result = q.run_topic(call, args, self.folder, out, "gauge")
        self.assertTrue(all(r["status"] == "repair" for r in result["attempts"]))
        self.assertFalse(result["delivery_authorized"])
        return result, [name for name in names if name.startswith("author-")]

    def test_spent_external_brief_ticket_stops_story_rewrites(self):
        ledger = self.folder.parent / "job.sqlite3"
        with patch.dict(os.environ, {ENVIRONMENT_KEY: str(ledger), "BRIEFGEN_REPAIR_LIMIT": "1"}):
            self.assertEqual(q.claim(ledger, "brief", "edit", 2), 1)
            result, names = self.short_story(self.folder.parent / "out")
            self.assertEqual(names, ["author-narration-01"])
            self.assertEqual(result["status"], "repair_budget_exhausted")
            self.assertEqual(result["repair_tickets"], [])
            self.assertEqual(result["findings"], result["attempts"][0]["findings"])

    def test_saved_brief_continues_with_only_one_ticket_and_resume_is_idempotent(self):
        out = self.folder.parent / "story"
        with patch.dict(os.environ, {"BRIEFGEN_REPAIR_LIMIT": "3"}):
            os.environ.pop(ENVIRONMENT_KEY, None)
            settings = bind_budget(self.folder)
            ledger = Path(settings["ledger"])
            for i in range(1, 3):
                self.assertEqual(q.claim(ledger, "brief", "edit", i+1), i)
            q.save(self.folder / "terminal.json", {"status": "accepted", "bundle_sha256": q.digest(self.bundle),
                                                    "repair_budget": settings, "repaired": True,
                                                    "repair_history": ticket_history(settings)})
            result, names = self.short_story(out)
            self.assertEqual(names, ["author-narration-01", "author-narration-02"])
            self.assertEqual(result["repair_tickets"], [{"attempt": 2, "ticket": 3}])
            self.assertEqual(result["status"], "repair_budget_exhausted")
            self.assertEqual(self.short_story(out), (result, []))
            self.assertIsNone(q.claim(ledger, "story", "extra", 3))
            with patch.dict(os.environ, {ENVIRONMENT_KEY: str(out / "other.sqlite3")}):
                with self.assertRaisesRegex(ValueError, "shared repair budget"):
                    self.short_story(out)
            ledger.unlink()
            with self.assertRaisesRegex(ValueError, "shared repair budget"):
                self.short_story(out)
            for i in (1, 2):
                q.claim(ledger, "brief", "edit", i+1)
            with self.assertRaisesRegex(ValueError, "prior tickets"):
                self.short_story(out)
            self.assertEqual(q.read(out / "terminal-outcome.json"), result)

    def test_intake_return_inherits_the_original_ledger_and_checks_tickets(self):
        root = self.folder.parent
        with patch.dict(os.environ, {"BRIEFGEN_REPAIR_LIMIT": "1"}):
            os.environ.pop(ENVIRONMENT_KEY, None)
            settings = bind_budget(root)
            ledger = Path(settings["ledger"])
            q.claim(ledger, "brief", "repair", 2)
            receipt = {"status": "accepted", "bundle_sha256": q.digest(self.bundle),
                       "repair_budget": settings, "repair_history": ticket_history(settings)}
            q.save(root / "terminal.json", receipt)
            bind_budget(self.folder, source=root, returning=True)
            with self.assertRaisesRegex(ValueError, "no saved approval"):
                self.short_story(root / "no-approval")
            q.save(self.folder / "terminal.json", receipt)
            result, names = self.short_story(root / "story")
            self.assertEqual(result["repair_budget"], settings)
            self.assertEqual(result["repair_history"], receipt["repair_history"])
            self.assertEqual(result["status"], "repair_budget_exhausted")
            self.assertEqual(names, ["author-narration-01"])
            ledger.unlink()
            q.claim(ledger, "unrelated", "edit", 2)
            with patch.object(q.Calls, "for_tandem") as server:
                args = q.parser().parse_args(["qualify", str(self.folder), "--out", str(root / "new-story")])
                with self.assertRaisesRegex(ValueError, "prior tickets"):
                    q.qualify_command(args)
                server.assert_not_called()

    def test_lower_limits_bound_the_number_of_story_revisions(self):
        for n in (0, 1, 3):
            with patch.dict(os.environ, {"BRIEFGEN_REPAIR_LIMIT": str(n)}):
                os.environ.pop(ENVIRONMENT_KEY, None)
                result, names = self.short_story(self.folder.parent / f"case-{n}")
                self.assertEqual(len(names), n+1)
                self.assertEqual(result["status"], "withheld")
                self.assertEqual(len(result["repair_tickets"]), n)
        with patch.dict(os.environ, {"BRIEFGEN_REPAIR_LIMIT": "4"}):
            with self.assertRaisesRegex(ValueError, "BRIEFGEN_REPAIR_LIMIT"):
                self.short_story(self.folder.parent / "invalid")
