from contextlib import nullcontext, redirect_stderr, redirect_stdout
from copy import deepcopy
from io import StringIO
import json
import os
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

try:
    from briefgen.repair_budget import ENVIRONMENT_KEY
    from briefgen.review_bundle import evaluate, read_packet_trial
    from scripts.research_benchmark import make_bundle
    from scripts.research_integrated_workflow import trial
    import researched_story
    import review_saved_briefs
    import story_qualification as q
    import storygen
except ModuleNotFoundError as error:
    if error.name not in {"briefgen", "briefgen.review_bundle", "scripts.research_benchmark",
                          "scripts.research_integrated_workflow"}:
        raise
    q = None


QUESTION = "What depth did the class record at noon?"
RULE = "The gauge measures rainfall depth in millimeters."
READING = "At noon the gauge showed 12 mm of rain."


@unittest.skipIf(q is None, "requires the companion experimental review checkout")
class PacketEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.root = Path(self.enterContext(TemporaryDirectory()))
        self.enterContext(patch.dict(os.environ, {"BRIEFGEN_REPAIR_LIMIT": "2"}))
        os.environ.pop(ENVIRONMENT_KEY, None)
        self.directory = self.root / "review"
        self.out = self.root / "story"
        source = self.root / "input"
        bundle = make_bundle(source, ("depth", "citation", QUESTION, RULE, "Card 85. " + READING,
                                      READING, "Signed card."), False)
        content = bundle["brief"]["content"]
        content["facts"][1].update(proposition=RULE)
        content["conclusion"]["explanation"] = READING.replace("12", "21")
        request, pack, draft = (bundle[k] for k in ("request", "evidence", "brief"))
        request["material"] = [{"id": "guess", "text": "Someone guessed 21 mm.", "status": "lead"},
                               {"id": "alternate", "text": "Assume 36 mm for another day.", "status": "hypothetical"}]
        pack.update(material=request["material"], request_sha256=q.digest(request))
        draft.update(request_sha256=q.digest(request), evidence_sha256=q.digest(pack))

        def reviewer(label, inputs, schema, token):
            change = {"location": "conclusion[0]", "reason": "The card records 12 mm.", "replacement": READING}
            answer = {"basis": "Use the signed noon reading.", "unresolved": [],
                      "findings": [change] if label == "review-01" else []}
            return {"token": token, "id": label, "final": json.dumps(answer), "execution": True}

        self.report = trial(bundle, source / "retrieval", self.directory, reviewer, packet_evidence=True)
        self.document = q.read(self.directory / "bundle.json")
        self.ledger = q.build_ledger(self.document, self.directory)
        self.script = [{"id": f"u{i}", "text": text, "pause_after_ms": 0}
                       for i, text in enumerate([QUESTION, RULE, READING], 1)]
        self.narration = {"title": "Observing rainfall", "voice_direction": "clear", "script": self.script}
        self.duration = q.duration_budget({}, 40, 30, 75)

    def test_complete_source_key_without_assigning_every_source_to_every_fact(self):
        ledger = self.ledger
        original, budget = read_packet_trial(self.document, self.directory)
        self.assertEqual(budget, ledger["packet_budget"])
        self.assertEqual(q.story_version(ledger), "StoryCues/3")
        self.assertNotIn("claim_support", ledger)
        self.assertNotIn("citations", ledger)
        self.assertEqual(ledger["facts"]["f2"]["evidence_ids"], ["s1"])
        self.assertEqual(set(ledger["origins"]), {"s1", "s2", "alternate"})
        saved = q.story_ledger(ledger)
        self.assertEqual(saved["content"], original["brief"]["content"])
        self.assertEqual(saved["material"], [original["request"]["material"][1]])
        self.assertEqual(saved["source_records"], original["evidence"]["sources"])
        self.assertEqual(saved["evidence_policy"], "PacketEvidence/1")
        state = {"intake": {"answer": READING}}
        for packet in (q.narration_packet(ledger, state, self.duration, []),
                       q.fact_review_packet(ledger, self.narration),
                       q.prose_review_packet(ledger, self.narration, state, self.duration, 40, 26),
                       q.cue_review_packet(ledger, self.narration, {"beats": []}, self.duration)):
            self.assertEqual(packet["request"], original["request"])
            self.assertEqual(packet["brief"], saved["content"])
            self.assertEqual(packet["evidence_policy"], saved["evidence_policy"])
            self.assertEqual(packet["evidence_index"].keys(), {"s1", "s2"})
            for row in original["evidence"]["passages"]:
                pid = row["id"]
                self.assertEqual(saved["evidence"][pid], row["quote"])
                for key in ("start", "end", "source_id"):
                    self.assertEqual(saved["passage_locations"][pid][key], row[key])
                    self.assertEqual(packet["evidence_index"][pid][key], row[key])
                self.assertEqual(packet["evidence_index"][pid]["quote"], row["quote"])
        legacy = q.build_ledger(original, self.directory)
        self.assertNotIn("12", q.allowed_numbers(legacy, legacy["facts"]))
        self.assertNotIn("evidence_policy", q.story_context(legacy))
        self.assertEqual(q.skill_path("review-facts.md", legacy), q.SKILLS / "review-facts.md")
        self.assertEqual(q.fact_review_schema(legacy), q.FACT_REVIEW)
        for schema in (q.PROSE_REVIEW, q.CUE_REVIEW):
            self.assertEqual(q.review_schema(legacy, schema), schema)
            props = q.review_schema(ledger, schema)["properties"]["findings"]["items"]["properties"]
            self.assertNotIn("fact_ids", props)
            self.assertNotIn("missing_citation", props["kind"]["enum"])
        with self.assertRaises(ValueError):
            q.check_narration(self.narration, legacy, self.duration)

    def test_native_statement_hints_survive_without_changing_story_permissions(self):
        original = self.document["reviewed_bundle"]
        change = {"location": "conclusion[0]", "reason": "Recover the signed reading.", "grounds": [],
                  "add_evidence": [{"source": "s2", "quote": "12 mm of rain"}]}
        answer = {"basis": "The record supplies the value.", "findings": [change], "unresolved": []}
        _, bound = evaluate(original, self.directory / "retrieval", q.digest(original),
                            json.dumps(answer), execution=True)
        legacy = q.build_ledger(bound, self.directory)
        self.assertEqual(q.story_version(legacy), "StoryCues/2")
        self.assertEqual(set(legacy["claim_support"]), {"conclusion[0]"})
        answer["findings"] = []

        def reviewer(label, inputs, schema, token):
            return {"token": token, "id": label, "final": json.dumps(answer), "execution": True}

        nxt = self.root / "rereview"
        trial(bound, self.directory / "retrieval", nxt, reviewer, packet_evidence=True)
        ledger = q.build_ledger(q.read(nxt / "bundle.json"), nxt)
        self.assertEqual(q.story_version(ledger), "StoryCues/3")
        for record in (q.story_ledger(ledger), q.story_context(ledger)):
            self.assertEqual(record["statement_citations"], {"conclusion[0]": ["s2"]})
            self.assertNotIn("claim_support", record)
        self.assertEqual(q.allowed_numbers(ledger, []), {"12"})

    def test_acquisition_details_reach_story_authors_and_reviewers(self):
        # Reuse the original caller's object. Its edits must not alter the first ledger.
        previous = deepcopy(q.story_ledger(self.ledger))
        original = self.document["reviewed_bundle"]
        pack = original["evidence"]
        src = pack["sources"][-1]
        src.update(publisher="Hill archive", url="https://hill.example/gauge-95", retrieved_at="2026-06-02")
        original["brief"]["evidence_sha256"] = q.digest(pack)
        retrieval = self.root / "input/retrieval"
        path = retrieval / f"r1-{src['id']}.json"
        record = q.read(path)
        record["result"].update(publisher=src["publisher"], page=src["url"], retrieved=src["retrieved_at"])
        q.save(path, record)
        expected = {src["id"]: {k: src[k] for k in ("publisher", "url", "retrieved_at")}}

        def respond(label, inputs, schema, token):
            self.assertEqual(json.loads(inputs[1]["content"])["web_sources"], expected)
            answer = {"basis": "Use the noon gauge record.", "findings": [], "unresolved": []}
            return dict(id=label, token=token, execution=True, final=json.dumps(answer))

        out = self.root / "web"
        trial(original, retrieval, out, respond, packet_evidence=True)
        ledger = q.build_ledger(q.read(out / "bundle.json"), out)
        state = {"intake": {"answer": READING}}
        packets = [q.narration_packet(ledger, state, self.duration, []), q.fact_review_packet(ledger, self.narration),
                   q.prose_review_packet(ledger, self.narration, state, self.duration, 40, 26),
                   q.cue_review_packet(ledger, self.narration, {"beats": []}, self.duration)]
        for packet in packets:
            self.assertEqual(packet["web_sources"], expected)
            self.assertEqual(packet["evidence_index"]["s2"]["source_id"], src["id"])
            self.assertEqual(packet["evidence_index"]["s2"]["quote"], "Card 85. " + READING)
        self.assertEqual(q.allowed_numbers(ledger, []), {"12"})
        self.assertEqual(previous, q.story_ledger(self.ledger))
        self.assertNotIn("web_sources", q.story_context(self.ledger))
        self.assertNotIn("web_sources", q.story_context(q.build_ledger(original, out)))

    def test_spoken_numerals_use_the_reviewed_lesson_only(self):
        self.assertEqual(q.allowed_numbers(self.ledger, []), {"12"})
        self.assertEqual(q.check_narration(self.narration, self.ledger, self.duration)[0], [])
        for value in ("21 mm", "85 mm", "36 mm", "85mm", "21.5mm", "−12mm", ".12mm", "12e3mm"):
            narration = deepcopy(self.narration)
            narration["script"][-1]["text"] = READING.replace("12 mm", value)
            findings, _ = q.check_narration(narration, self.ledger, self.duration)
            self.assertEqual([f["kind"] for f in findings], ["numeric"], value)
        self.assertEqual(q.lesson_numerals("s2: 12mm, 1,700.5kWh, 7.6e2 and -.5."), {"12", "1700.5", "7.6e2", "-0.5"})
        self.assertEqual(q.lesson_numerals("M 6; 1.44Mw; 10²; 10⁻³."), {"6", "1.44", "10²", "10⁻³"})
        self.assertEqual(q.lesson_numerals("3,000x at the 25th percentile"), {"3000", "25"})
        self.assertEqual(q.numeric_tokens("25th; 12 mm; 1.44Mw"), {"12"})
        self.script[1]["fact_ids"] = []
        with self.assertRaises(ValueError):
            q.check_narration(self.narration, self.ledger, self.duration)

    def test_card_number_cannot_supply_a_measurement_in_the_title_or_picture(self):
        self.narration["title"] = "Recording 85 mm"
        issues, _ = q.check_narration(self.narration, self.ledger, self.duration)
        self.assertEqual([(row["owner"], row["location"]) for row in issues], [("narration", "title")])
        beats = self.beats()
        for quantity, expected in (("85mm", ["beats/b3"]), ("12 mm", [])):
            beats[-1]["description"] = f"Label the gauge reading {quantity}."
            issues, _ = q.check_cues({"beats": beats}, self.narration, self.ledger, self.duration)
            self.assertEqual([row["location"] for row in issues], expected)

    def review(self, narration=None):
        narration = narration or self.narration
        lines = [{"id": "title", "text": narration["title"]}, *narration["script"]]
        return {"claims": [{"utterance_id": u["id"], "quote": u["text"], "basis": "The record agrees.",
                            "verdict": "supported"} for u in lines], "findings": []}

    def test_spoken_review_retains_the_actual_objection_and_requires_coverage(self):
        def check(record):
            return q.check_fact_review(record, self.narration, self.ledger)
        self.assertEqual(check(self.review())["status"], "accept")
        review = self.review()
        for verdict in ("contradicted", "unsupported", "out_of_scope"):
            review["claims"][-1].update(verdict=verdict, basis="Test objection.")
            result = check(review)
            self.assertEqual(result["status"], "reject")
            issue, = result["findings"]
            self.assertEqual((issue["location"], issue["quote"], issue["kind"]), ("script/u3", READING, verdict))
            self.assertEqual(issue["observation"], "Test objection.")
        for bad in ({"fact_ids": ["f2"]}, {"claim_locations": []}, {"quote": "At midnight."},
                    {"quote": "12 Mm"}, {"quote": "12 m"}, {"quote": "2 mm"}, {"basis": ""}):
            review = self.review()
            review["claims"][-1].update(bad)
            with self.assertRaises(ValueError):
                check(review)
        review = self.review()
        review["claims"].pop()
        with self.assertRaisesRegex(ValueError, "cover every"):
            check(review)

    def test_clearance_covers_the_actual_title_and_every_numeral_occurrence(self):
        def check(review):
            return q.check_fact_review(review, self.narration, self.ledger)

        self.narration["title"] = "At noon the gauge showed 12 m"
        packet = q.fact_review_packet(self.ledger, self.narration)
        self.assertEqual(packet["title"], self.narration["title"])
        self.assertEqual(len(packet["script"]), 3)
        record = self.review()
        record["claims"].pop(0)
        with self.assertRaisesRegex(ValueError, "title"):
            check(record)
        record = self.review()
        record["claims"][0].update(quote="12 m", verdict="contradicted", basis="The card gives millimeters.")
        result = check(record)
        self.assertEqual(result["status"], "reject")
        self.assertEqual([(item["location"], item["quote"]) for item in result["findings"]], [("title", "12 m")])
        record["findings"] = [{"kind": "contradicted", "location": "title", "quote": "12 m",
                               "observation": "Wrong unit.", "correction": "Give the observation as 12 mm."}]
        self.assertEqual(check(record)["findings"], record["findings"])
        self.narration["title"] = "A measurement at noon"
        self.script[-1]["text"] = "At noon the gauge showed 12 mm. Enter 12 m."
        for quote in ("At noon", "the gauge showed 12 mm", "Enter 12 m"):
            record = self.review()
            record["claims"][-1].update(quote=quote)
            with self.assertRaisesRegex(ValueError, "u3.*12"):
                check(record)
        record["claims"][-1].update(verdict="contradicted", basis="The unit is mm.")
        self.assertEqual(check(record)["status"], "reject")
        self.script[-1]["text"] = "At noon the gauge showed 12 mm. Enter 12 mm."
        record = self.review()
        record["claims"][-1].update(quote="12 mm")
        with self.assertRaisesRegex(ValueError, "unique"):
            check(record)
        record["claims"][-1].update(quote="At noon the gauge showed 12 mm.")
        record["claims"].append({**record["claims"][-1], "quote": "Enter 12 mm."})
        self.assertEqual(check(record)["status"], "accept")
        self.script[-1]["id"] = "title"
        with self.assertRaisesRegex(ValueError, "reserved"):
            q.check_narration(self.narration, self.ledger, self.duration)

    def test_two_objections_in_one_utterance_reach_the_repair_together(self):
        self.script[-1]["text"] = "Card 85 records rain. The gauge showed 21 mm."
        review = self.review()
        review["claims"][-1].update(quote="Card 85 records rain.", verdict="out_of_scope",
                                    basis="The card number was not taught.")
        review["claims"].append({"utterance_id": "u3", "quote": "21 mm",
                                 "verdict": "contradicted", "basis": "The card says 12 mm."})
        for explicit in (False, True):
            if explicit:
                review["findings"] = [{"kind": "out_of_scope", "location": "script/u3",
                                       "quote": "Card 85 records rain.", "observation": "Extraneous.",
                                       "correction": "Keep just the measured depth."}]
            result = q.check_fact_review(review, self.narration, self.ledger)
            self.assertEqual(result["status"], "reject")
            self.assertEqual([row["quote"] for row in result["findings"]], ["Card 85 records rain.", "21 mm"])
            self.assertEqual(result["findings"][1]["observation"], "The card says 12 mm.")
            if explicit:
                self.assertEqual(result["findings"][0], review["findings"][0])

    def test_legacy_cli_and_saved_planner_withhold_before_model_use(self):
        with self.assertRaises(ValueError):
            review_saved_briefs.review_topic(self.out, None, self.directory, {}, "rain", profile="scoped")
        cases = self.root / "cases.json"
        q.save(cases, {"rain": self.directory.name})
        args = q.parser().parse_args(["benchmark", "--cases", str(cases), "--root", str(self.root),
                                      "--out", str(self.root / "benchmark")])
        with patch.object(q.Calls, "for_tandem") as model, self.assertRaisesRegex(ValueError, "benchmark approval"):
            q.benchmark_command(args)
        model.assert_not_called()
        for command, result in (("brief-intake", "intake-outcome.json"), ("run", "terminal-outcome.json")):
            out = self.root / command
            args = ["storygen", command, str(self.directory / "bundle.json"), "--out", str(out)]
            with patch("sys.argv", args), patch.object(researched_story, "Calls") as model, \
                    redirect_stdout(StringIO()), redirect_stderr(StringIO()):
                storygen.main()
                model.assert_not_called()
            self.assertEqual(q.read(out / result)["status"], "unsupported_brief_version")

    def test_changed_review_or_role_blocks_before_runtime_selection(self):
        document = deepcopy(self.document)
        document["reviewed_bundle"]["request"]["material"][1]["status"] = "approved"
        for change in (document, {**self.document, "schema_version": "BriefBundle/1"},
                       {**self.document, "outcome_sha256": "0" * 64}):
            q.save(self.directory / "bundle.json", change)
            with patch.object(q.Calls, "for_tandem") as model, self.assertRaises(ValueError):
                q.qualify_command(self.args())
            model.assert_not_called()
        q.save(self.directory / "bundle.json", self.document)
        next((self.directory / "retrieval").glob("*.raw")).write_bytes(b"altered")
        with self.assertRaisesRegex(ValueError, "snapshot"):
            q.build_ledger(self.document, self.directory)

    def args(self):
        return q.parser().parse_args(["qualify", str(self.directory), "--out", str(self.out),
                                      "--speaking-rate", "40", "--min-seconds", "30", "--max-seconds", "75"])

    def beats(self):
        return [{"id": f"b{i}", "utterance_id": u["id"], "phrase": " ".join(u["text"].split()[:2]),
                  "description": "Show the observation card.", "relationship_ids": [], "visual_kind": "shapes"}
                for i, u in enumerate(self.script, 1)]

    def cue_review(self, beats):
        return {"checks": [{"beat_id": b["id"], "cue_quote": b["phrase"], "description_quote": b["description"],
                            "relationship_ids": [], "verdict": "supported", "basis": "Matches."}
                           for b in beats], "coverage": [], "findings": []}

    def prose_review(self, narration):
        return {"coverage": [
            {"requirement": k, "status": "covered" if k == "conclusion" else "not_applicable",
             "quote": narration["script"][-1]["text"], "basis": "Fixture."} for k in q.COVERAGE_NAMES],
            "claims": [{"location": "script/" + u["id"], "quote": u["text"], "verdict": "clear", "basis": "Clear."}
                       for u in narration["script"]], "findings": []}

    def test_cue_clearance_cannot_change_the_unit_or_skip_the_value(self):
        beats = self.beats()
        beats[-1]["description"] = "Show a measurement of 12 mm."
        review = self.cue_review(beats)

        def check():
            return q.check_cue_review(review, {"beats": beats}, self.narration, self.ledger)

        for quote in ("Show a measurement of 12 Mm.", "Show a measurement of 12 m", "Show a measurement", "2 mm"):
            review["checks"][-1]["description_quote"] = quote
            with self.assertRaises(ValueError):
                check()
        review["checks"][-1]["description_quote"] = "12 mm"
        self.assertEqual(check()["status"], "accept")

    def test_answer_and_disputed_gaps_use_the_lesson_without_the_bibliography(self):
        seen = {}

        def call(name, skill, packet, schema, limit):
            seen[name] = packet
            self.assertEqual(skill.parent, q.SKILLS / "packet")
            self.assertEqual(q.skill_hashes(self.ledger)[skill.name], q.sha(skill))
            task = {k: v for k, v in self.ledger["request"].items()
                    if k not in ("delivery", "schema_version", "material")}
            self.assertEqual({k: v for k, v in packet.items() if k not in ("answer", "brief", "observations")}, task)
            if name == "intake-complete":
                self.assertEqual(packet, {**task, "answer": READING})
                return {"status": "complete", "reason": "Noon reading."}
            self.assertEqual(packet["brief"], self.ledger["content"])
            if name == "intake-answer":
                return {"answer": READING, "gap": None}
            self.assertEqual(packet["observations"][0]["quote"], RULE)
            return q.validate(schema, {"decisions": [
                {"index": 2, "status": "present", "quote": "The supplied record."},
                {"index": 1, "status": "present", "quote": "12 mm"}]})

        q.intake(call, self.root, self.ledger, {})
        findings = [q.finding("missing_step", "brief", RULE, text, "Include it.", owner="brief")
                    for text in ("Which reading?", "What scope?")]
        repairs, other = q.route(findings, call, self.root, self.ledger, 1)
        self.assertEqual(list(seen), ["intake-answer", "intake-complete", "verify-brief-gap-01"])
        self.assertEqual(other, [])
        self.assertEqual([r["verified_in_brief"]["quote"] for r in repairs], ["12 mm", "The supplied record."])
        self.assertTrue(all(r["owner"] == "narration" for r in repairs))

    def test_gap_review_cannot_invent_or_skip_the_second_passage(self):
        issue = q.finding("missing_step", "brief", RULE, "Which reading?", "Include it.", owner="brief")
        first = {"index": 1, "status": "present", "quote": RULE}
        for change in ({"index": 1}, {"quote": "2 mm"}, {"quote": "12 m"}, {"quote": "12 Mm"},
                       {"quote": "85"}, {"quote": "21 mm"}, {"quote": "36 mm"}, {"quote": "s1"},
                       {"quote": None}, {"quote": "record.\nWhat depth"}, {"status": "uncertain", "quote": None},
                       {"status": "absent", "quote": None}):
            last = dict({"index": 2, "status": "present", "quote": READING}, **change)
            findings = [dict(issue), dict(issue)]
            with self.subTest(change=change), self.assertRaises(q.Stop) as stopped:
                q.route(findings, lambda *a: {"decisions": [first, last]}, self.root, self.ledger, 1)
            self.assertEqual(stopped.exception.status, "reviewer_error")
            self.assertEqual(findings, [issue, issue])
            receipt = q.read(self.root / "verify-brief-gap-01-result.json")
            self.assertEqual(receipt["decision"]["decisions"], [first, last])
        # A JSON Schema integer can also have an integral floating-point representation.
        reply = {"decisions": [dict(first, index=1.0)]}
        self.assertEqual(q.route([issue], lambda *a: reply, self.root, self.ledger, 1)[0][0]["owner"], "narration")

    def test_prose_finding_must_quote_one_real_teaching_field(self):
        result = self.prose_review(self.narration)
        result["findings"] = [{"kind": "missing_step", "location": "brief",
                               "quote": "", "observation": "Explain it.", "correction": "Include it."}]
        for quote in ("2 mm", "12 m", "12 Mm", "Card 85.", "record.\nWhat depth"):
            result["findings"][0]["quote"] = quote
            with self.subTest(quote=quote), self.assertRaisesRegex(ValueError, "brief finding"):
                q.check_prose_review(result, self.narration, self.ledger, self.duration, 40)
        result["findings"][0]["quote"] = "12 mm"
        checked = q.check_prose_review(result, self.narration, self.ledger, self.duration, 40)
        self.assertEqual(checked["findings"], result["findings"])

    def test_uncertain_gap_blocks_the_author_before_the_last_ticket(self):
        prose = self.prose_review(self.narration)
        prose["findings"] = [{"kind": "missing_step", "location": "brief", "quote": RULE,
                              "observation": "Does the card give a noon reading?", "correction": "Show it."}]
        responses = {
            "intake-answer": {"answer": READING, "gap": None},
            "intake-complete": {"status": "complete", "reason": "Reading given."},
            "author-narration-01": self.narration, "author-cues-01": {"beats": self.beats()},
            "review-facts-01": self.review(), "review-prose-01": prose, "review-cues-01": self.cue_review(self.beats()),
            "verify-brief-gap-01": {"decisions": [{"index": 1, "status": "uncertain", "quote": None}]},
        }

        def call(name, skill, packet, schema, limit):
            return q.validate(schema, responses.pop(name))

        call.identity = {"fixture": True}
        state = q.run_topic(call, self.args(), self.directory, self.out, "review")
        self.assertFalse(responses)
        self.assertEqual(state["status"], "reviewer_error", state)
        self.assertEqual(state["diagnosis"], "intake-reviewer")
        self.assertEqual(state["repair_tickets"], [])
        self.assertEqual(state["repair_history"], self.report["repair_history"])
        self.assertFalse((self.out / "final.json").exists())
        self.assertEqual(q.run_topic(call, self.args(), self.directory, self.out, "review"), state)

    def test_unit_objections_reach_the_author_with_source_context_and_fresh_checks(self):
        # All digits occur in the lesson. Supply the two judgments; measure routing only.
        wrong = deepcopy(self.narration)
        wrong["title"] = "Recording 12 m"
        wrong["script"][-1]["text"] = READING.replace("12 mm", "12 m")
        self.assertFalse(q.check_narration(wrong, self.ledger, self.duration)[0])
        rejected = self.review(wrong)
        for i in (0, -1):
            rejected["claims"][i].update(quote="12 m", verdict="contradicted", basis="The unit is mm.")
        calls = []
        beats = self.beats()

        def call(name, skill, packet, schema, limit):
            calls.append(name)
            if name == "intake-answer":
                return {"answer": READING, "gap": None}
            if name == "intake-complete":
                return {"status": "complete", "reason": "A noon reading."}
            self.assertEqual(packet["request"], self.ledger["request"])
            self.assertEqual(packet["evidence_index"]["s2"]["quote"], "Card 85. " + READING)
            first = name.endswith("01")
            current = wrong if first else self.narration
            if name.startswith("author-narration"):
                if not first:
                    self.assertEqual(packet["previous_narration"], wrong)
                    repairs = packet["required_repairs"]
                    self.assertEqual([r["location"] for r in repairs], ["title", "script/u3"])
                    for row in repairs:
                        self.assertEqual((row["quote"], row["observation"]), ("12 m", "The unit is mm."))
                        self.assertNotIn("fact_ids", row)
                return q.validate(schema, current)
            if name.startswith("author-cues"):
                return q.validate(schema, {"beats": beats})
            self.assertEqual(packet["script"][-1]["text"], current["script"][-1]["text"])
            if name.startswith("review-facts"):
                self.assertEqual(packet["title"], current["title"])
                return q.validate(schema, rejected if first else self.review())
            if name.startswith("review-prose"):
                return q.validate(schema, self.prose_review(current))
            self.assertTrue(name.startswith("review-cues"))
            return q.validate(schema, self.cue_review(beats))

        call.identity = {"fixture": True}
        run = q.run_topic(call, self.args(), self.directory, self.out, "review")
        self.assertEqual(run["status"], "accepted", run)
        self.assertEqual(run["repair_tickets"], [{"attempt": 2, "ticket": 2}])
        self.assertEqual(len(calls), 12)
        self.assertEqual(calls[-3:], ["review-facts-02", "review-prose-02", "review-cues-02"])
        final = q.read(self.out / "final.json")
        self.assertEqual((final["title"], final["script"]), (self.narration["title"], self.script))

    def test_lost_brief_ticket_during_narration_does_not_restart_the_budget(self):
        ledger = Path(self.report["repair_budget"]["ledger"])

        def call(name, skill, packet, schema, limit):
            if name == "intake-answer":
                return {"answer": READING, "gap": None}
            if name == "intake-complete":
                return {"status": "complete", "reason": "A noon reading."}
            self.assertEqual(name, "author-narration-01")
            ledger.unlink()
            self.script[-1]["text"] = "The gauge recorded 85 mm."
            return self.narration

        call.identity = {"fixture": True}
        with self.assertRaisesRegex(ValueError, "prior tickets"):
            q.run_topic(call, self.args(), self.directory, self.out, "review")
        self.assertFalse(ledger.exists())
        self.assertFalse((self.out / "final.json").exists())

    def test_damaged_trial_history_stops_before_story_runtime_selection(self):
        for change in ({"ticket": 2}, {"ticket": None}, {"ticket": True}, {"response_id": "different"}):
            report = deepcopy(self.report)
            report["history"][0].update(change)
            q.save(self.directory / "outcome.json", report)
            q.save(self.directory / "bundle.json", dict(self.document, outcome_sha256=q.digest(report)))
            with self.subTest(change=change), patch.object(q.Calls, "for_tandem") as model, \
                    self.assertRaises(ValueError):
                q.qualify_command(self.args())
            model.assert_not_called()

    def test_failed_story_revision_keeps_its_charge_and_resumes_without_a_new_call(self):
        wrong = deepcopy(self.narration)
        wrong["script"][-1]["text"] = "At noon the gauge showed 85 mm of rain."
        names = []

        def call(name, *args):
            names.append(name)
            if name.startswith("author-narration-02"):
                raise RuntimeError("second authoring call failed")
            return {"intake-answer": {"answer": READING, "gap": None},
                    "intake-complete": {"status": "complete", "reason": "A noon reading."},
                    "author-narration-01": wrong}[name]

        call.identity = {"fixture": True}
        state = q.run_topic(call, self.args(), self.directory, self.out, "review")
        self.assertEqual(state["status"], "infrastructure_error")
        self.assertEqual(len(state["attempts"]), 1)
        self.assertEqual(state["repair_tickets"], [{"attempt": 2, "ticket": 2}])
        self.assertEqual(q.run_topic(call, self.args(), self.directory, self.out, "review"), state)
        self.assertEqual(names, ["intake-answer", "intake-complete", "author-narration-01",
                                 "author-narration-02", "author-narration-02-retry1"])
        self.assertIsNone(q.claim(Path(state["repair_budget"]["ledger"]), "next", "revision", 2))

    def test_qualification_resumes_without_calls_and_audits_provenance(self):
        beats = self.beats()
        wrong = deepcopy(beats)
        wrong[-1]["description"] = "Show 85 mm on the gauge."
        responses = {
            "intake-answer": {"answer": READING, "gap": None},
            "intake-complete": {"status": "complete", "reason": "A noon reading."},
            "author-narration-01": self.narration, "author-cues-01": {"beats": wrong},
            "author-cues-02": {"beats": beats}, "review-facts-02": self.review(),
            "review-prose-02": self.prose_review(self.narration),
            "review-cues-02": self.cue_review(beats),
        }

        def call(name, skill, packet, schema, limit):
            if name.startswith("intake-"):
                self.assertNotIn("evidence_index", packet)
            else:
                self.assertEqual(packet["evidence_index"]["s2"]["quote"], "Card 85. " + READING)
            if name.startswith(("author-narration", "review-facts")):
                self.assertEqual(skill.parent, q.SKILLS / "packet")
            return q.validate(schema, responses.pop(name))

        call.identity = {"fixture": True}
        server = type("Server", (), {"tandem": lambda self, root: nullcontext(call)})()
        with patch.object(q.Calls, "for_tandem", return_value=server), \
                patch.object(q, "clone_call", return_value=call), redirect_stdout(StringIO()):
            q.qualify_command(self.args())
            self.assertFalse(responses)
            q.qualify_command(self.args())
        state = q.read(self.out / "terminal-outcome.json")
        self.assertEqual(state["status"], "accepted", state)
        self.assertEqual(state["qualification_credit"], 0)
        self.assertFalse(state["render_submitted"] or state["delivery_authorized"])
        self.assertEqual(state["repair_budget"], self.report["repair_budget"])
        self.assertEqual(state["repair_tickets"], [{"attempt": 2, "ticket": 2}])
        self.assertEqual(state["repair_history"][:1], self.report["repair_history"])
        story = q.read(self.out / "final.json")
        self.assertEqual(story["schema_version"], "StoryCues/3")
        self.assertEqual(story["ledger"], q.story_ledger(self.ledger))
        self.assertEqual(story["intake"]["ledger_sha256"], q.digest(story["ledger"]))
        self.assertEqual(story["script"], self.script)
        for field, bad in (("delivery_authorized", True), ("render_submitted", True),
                           ("qualification_credit", 1), ("evidence_policy", "BriefBundle/1"),
                           ("repair_history", []), ("repair_history", state["repair_history"][:1]),
                           ("repair_tickets", []), ("repair_tickets", [{"attempt": 2, "ticket": 1}]),
                           ("repair_tickets", [{"attempt": 3, "ticket": 2}]),
                           ("attempts", []), ("attempts", state["attempts"][1:])):
            q.save(self.out / "terminal-outcome.json", {**state, field: bad})
            with patch.object(q.Calls, "for_tandem") as runtime, self.assertRaises(ValueError):
                q.qualify_command(self.args())
            runtime.assert_not_called()
        truncated = dict(state, attempts=[dict(state["attempts"][-1], attempt=1)], repair_tickets=[],
                         repair_history=state["repair_history"][:1])
        q.save(self.out / "terminal-outcome.json", truncated)
        with patch.object(q.Calls, "for_tandem") as runtime, self.assertRaisesRegex(ValueError, "accepted attempt"):
            q.qualify_command(self.args())
        runtime.assert_not_called()
        q.save(self.out / "terminal-outcome.json", state)

        def audit(name, skill, packet, schema, limit):
            self.assertEqual(packet["evidence_policy"], "PacketEvidence/1")
            self.assertEqual(packet["evidence_index"]["s2"]["quote"], "Card 85. " + READING)
            self.assertEqual(packet["story"]["script"], self.script)
            self.assertNotIn("outcome", packet)
            return {"verdict": "accept", "findings": []}

        q.save(self.root / "summary.json", {self.out.name: {"path": self.directory.name}})
        q.save(self.root / "run-configuration.json", {"speaking_rate_wpm": 40, "min_seconds": 30, "max_seconds": 75})
        args = q.parser().parse_args(["audit", "--run", str(self.root), "--root", str(self.root),
                                      "--out", str(self.root / "audit")])
        server = type("Server", (), {"tandem": lambda self, root: nullcontext(audit)})()
        with patch.object(q.Calls, "for_tandem", return_value=server):
            q.audit_command(args)
        record = q.read(args.out / "audit.json")[self.out.name]
        self.assertEqual(record["audit"], "accept", record)
        self.assertEqual(record["qualification_credit"], 0)
        self.assertEqual(record["deterministic"], [])
        path = self.out / "attempt-02.json"
        decision = q.read(path)
        self.assertEqual(decision["narration_call"], "author-narration-01")
        self.assertEqual(decision["cues_call"], "author-cues-02")
        q.save(path, dict(decision, repair_sha256="0" * 64))
        with patch.object(q.Calls, "for_tandem", return_value=server), self.assertRaisesRegex(
                ValueError, "accepted attempt"):
            q.audit_command(args)
        q.save(path, decision)
        for field in ("script", "title", "beats", "intake", "reviews"):
            altered = deepcopy(story)
            if field == "script":
                altered["script"][-1]["text"] = READING.replace("12 mm", "12 m")
            elif field == "title":
                altered["title"] = "The heaviest storm on record"
            elif field == "beats":
                altered["beats"][-1]["description"] = "Show 12 m on the gauge."
            elif field == "intake":
                altered["intake"]["answer"] = "The heaviest storm on record."
            else:
                altered["reviews"]["facts"] = "0" * 64
            altered["story_sha256"] = q.digest({k: v for k, v in altered.items() if k != "story_sha256"})
            q.save(self.out / "final.json", altered)
            q.save(self.out / "terminal-outcome.json", dict(state, final_sha256=altered["story_sha256"]))
            with self.subTest(field=field):
                with patch.object(q.Calls, "for_tandem") as runtime, self.assertRaisesRegex(
                        ValueError, "final story differs from the accepted attempt"):
                    q.qualify_command(self.args())
                runtime.assert_not_called()
                with patch.object(q.Calls, "for_tandem", return_value=server), self.assertRaisesRegex(
                        ValueError, "final story differs from the accepted attempt"):
                    q.audit_command(args)
        q.save(self.out / "final.json", story)
        q.save(self.out / "terminal-outcome.json", state)
        narration_path = self.out / "narration-01.json"
        q.save(narration_path, dict(self.narration, title="A storm"))
        with self.assertRaisesRegex(ValueError, "authoring outputs differ from the accepted attempt"):
            q.run_topic(call, self.args(), self.directory, self.out, "review")
        q.save(narration_path, self.narration)
        for field in ("evidence_policy", "passage_locations", "source_records", "material", "content", "evidence"):
            changed = deepcopy(story)
            del changed["ledger"][field]
            pin = changed["story_sha256"] = q.digest({k: v for k, v in changed.items() if k != "story_sha256"})
            problems, _ = q.audit_checks(changed, self.ledger, self.duration, final=True, expected_sha256=pin)
            self.assertIn("ledger", [row["location"] for row in problems])
        changed = deepcopy(story)
        changed["intake"]["ledger_sha256"] = "0" * 64
        pin = changed["story_sha256"] = q.digest({k: v for k, v in changed.items() if k != "story_sha256"})
        problems, _ = q.audit_checks(changed, self.ledger, self.duration, final=True, expected_sha256=pin)
        self.assertEqual([row["location"] for row in problems], ["ledger"])
        Path(state["repair_budget"]["ledger"]).unlink()
        with self.assertRaisesRegex(ValueError, "prior tickets"):
            q.run_topic(call, self.args(), self.directory, self.out, "review")
