"""Compare evidence availability and prompt sizes on the same scripted teaching revisions.

Use the companion Brief Generator analysis checkout on PYTHONPATH. No inference,
prior approvals, media, qualification, or writes to any original job.
"""
from argparse import ArgumentParser
from collections import Counter
from copy import deepcopy
import json
import os
from pathlib import Path
import re
from tempfile import TemporaryDirectory

from analysis.integrated_packet_cost import TRANSPORT, TRANSPORT_FILE, bound_actions
from analysis.integrated_packet_transport import fixtures
from analysis.integrated_revisions import fixture_answer
from analysis.integrated_transport import fixture_input
from briefgen.contracts import canonical, digest, read, validate
from briefgen.repair_budget import ENVIRONMENT_KEY
from briefgen.review_bundle import evaluate
from briefgen.runtime import generation_schema, sha
from scripts.research_integrated_workflow import trial
from scripts.research_q8_audit import upstream
from scripts.research_q8_capture import body, expected_text
from scripts.research_q8_diagnostic_ledger import first_write
import story_qualification as q


def teaching(ledger):
    script, beats = [], []
    relationships = list(ledger["relationships"])
    for i, row in enumerate(ledger["sections"], 1):
        text = row["explanation"]
        utterance = {"id": f"u{i}", "text": text, "pause_after_ms": 0}
        if "evidence_policy" not in ledger:
            utterance["fact_ids"] = row["fact_ids"]
        if "claim_support" in ledger:
            utterance["claim_locations"] = [k for k, c in ledger["claim_support"].items() if c["text"] in text]
        script.append(utterance)
        rels = relationships[i-1:i]
        description = ledger["relationships"][rels[0]]["description"] if rels else "Show this step."
        beats.append({"id": f"b{i}", "utterance_id": utterance["id"], "phrase": " ".join(text.split()[:3]),
                      "description": description, "relationship_ids": rels, "visual_kind": "shapes"})
    return {"title": ledger["request"]["question"], "voice_direction": "Clear.", "script": script}, {"beats": beats}


def measure(ledger, tokenizer, tmp):
    narration, cues = teaching(ledger)
    script = narration["script"]
    duration = q.duration_budget(ledger["request"]["delivery"], 150, 35, 75)
    state = {"intake": {"answer": ledger["content"]["conclusion"]["explanation"]}}
    issues, metrics = q.check_narration(narration, ledger, duration)
    estimate, words = metrics["estimated_seconds"], metrics["words"]
    packets = {}

    def capture(name, skill, packet, schema, limit):
        if (packet["request"] != ledger["request"] or packet["brief"] != ledger["content"]
                or packet.get("evidence_policy") != ledger.get("evidence_policy")
                or packet.get("claim_support") != ledger.get("claim_support")):
            raise ValueError("changed teaching or support mode")
        documents = {r["id"]: {k: r[k] for k in ("publisher", "url", "retrieved_at")}
                     for r in ledger.get("source_records", []) if not r["url"].startswith("urn:")}
        if packet.get("web_sources", {}) != documents:
            raise ValueError("missing or altered source details")
        for key, quote in ledger["evidence"].items():
            entry = packet["evidence_index"][key]
            if (entry["quote"] != quote or entry["publisher"] != ledger["passage_sources"][key]
                    or any(entry[k] != v for k, v in ledger.get("passage_locations", {}).get(key, {}).items())):
                raise ValueError("incomplete evidence")
        messages = [{"role": "system", "content": skill.read_text()},
                    {"role": "user", "content": canonical(packet).decode()}]
        wire = body(messages, schema=generation_schema(schema))
        ids = tokenizer.encode(expected_text(wire, False), add_special_tokens=False).ids
        packets[name] = {"tokens": len(ids), "request": digest(wire), "prompt": digest(ids),
                         "stage_limit": limit, "spare_12288": 12288 - len(ids) - limit,
                         "spare_24576": 24576 - len(ids) - wire["max_tokens"]}
        if name.startswith("author-"):
            return validate(schema, narration if "narration" in name else cues)

    repair = q.finding("unclear", "script/u1", script[0]["text"], "Unclear opening.", "Clarify the question.")
    cue_repair = q.finding("misaligned", "beats/b1", cues["beats"][0]["phrase"],
                           "Opening is late.", "Open on the first word.")
    for i in (1, 2):
        q.author_narration(capture, tmp, ledger, state, duration, i, [] if i == 1 else [repair], narration)
        q.author_cues(capture, tmp, ledger, narration, duration, i, [] if i == 1 else [cue_repair], cues)
    limit = max(3200, 2600 + 2 * words)
    capture("review-facts", q.skill_path("review-facts.md", ledger), q.fact_review_packet(ledger, narration),
            q.fact_review_schema(ledger), limit)
    capture("review-prose", q.SKILLS / "review-prose.md",
            q.prose_review_packet(ledger, narration, state, duration, estimate, words),
            q.review_schema(ledger, q.PROSE_REVIEW), limit)
    capture("review-cues", q.SKILLS / "review-cues.md", q.cue_review_packet(ledger, narration, cues, duration),
            q.review_schema(ledger, q.CUE_REVIEW), max(2600, 200 * len(cues["beats"])))
    numbers = []
    for row in script:
        eligible = q.allowed_numbers(ledger, row.get("fact_ids", ()), row.get("claim_locations", ()))
        used = (q.lesson_numerals if "evidence_policy" in ledger else q.numeric_tokens)(row["text"])
        numbers.append({"permitted": sorted(eligible), "used": sorted(used), "missing": sorted(used - eligible)})
    # The handoff digest includes the absolute path to the temporary repair ledger.
    saved = deepcopy(q.story_ledger(ledger))
    if saved.pop("bundle_sha256") != ledger["bundle_sha256"]:
        raise ValueError("lost handoff identity")
    return {"article": digest([r["text"] for r in script]), "duration": estimate, "numbers": numbers,
            "numeric_findings": [x["observation"] for x in issues if x["kind"] == "numeric"],
            "packets": packets, "version": q.story_version(ledger), "saved_projection": digest(saved)}


def check_extras(ledger):
    """Replace one line with a source-only value. Check the actual narration screen."""
    narration, _ = teaching(ledger)
    first = narration["script"][0]
    duration = {"min_seconds": 0, "max_seconds": 3600, "speaking_rate_wpm": 150}
    eligible = q.allowed_numbers(ledger, [])
    sources = q.lesson_numerals("\n".join(ledger["evidence"].values()))
    caller = q.lesson_numerals("\n".join(item["text"] for item in ledger["request"]["material"]))
    for token in sorted((sources | caller) - eligible):
        first["text"] = f"The measured value is {token}."
        issues, _ = q.check_narration(narration, ledger, duration)
        if not any(i["kind"] == "numeric" and i["location"] == f"script/{first['id']}"
                   and i["observation"] == f"Unsupported numeral(s): {token}." for i in issues):
            raise ValueError(f"extra numeral permitted: {token}")
    return {"source_only": sorted(sources - eligible), "caller_only": sorted(caller - eligible - sources)}


def scripted_clearance(narration):
    # An intentionally indiscriminate reviewer isolates the limits of structural checks.
    lines = [{"id": "title", "text": narration["title"]}, *narration["script"]]
    return {"claims": [{"utterance_id": line["id"], "quote": line["text"], "basis": "Scripted.",
                        "verdict": "supported"} for line in lines], "findings": []}


def quote_coverage(ledger):
    narration, cues = teaching(ledger)
    record = scripted_clearance(narration)
    if q.check_fact_review(record, narration, ledger)["status"] != "accept":
        raise ValueError("complete quotes should pass the structural check")
    checks = [{"beat_id": row["id"], "cue_quote": row["phrase"], "description_quote": row["description"],
               "relationship_ids": row["relationship_ids"], "verdict": "supported", "basis": "Scripted."}
              for row in cues["beats"]]
    coverage = [{"relationship_id": rid, "status": "covered", "basis": "Scripted.",
                 "beat_ids": [b["id"] for b in cues["beats"] if rid in b["relationship_ids"]]}
                for rid in ledger["relationships"]]
    review = {"checks": checks, "coverage": coverage, "findings": []}
    if q.check_cue_review(review, cues, narration, ledger)["status"] != "accept":
        raise ValueError("complete cue quotes should pass the structural check")
    results = {}
    for field, reader, rows, key in (
        ("claims", lambda: q.check_fact_review(record, narration, ledger), record["claims"], "quote"),
        ("beats", lambda: q.check_cue_review(review, cues, narration, ledger), checks, "description_quote"),
    ):
        counted = Counter(lines=len(rows), numerals=0, numeric_lines=0, omission_rejected=0)
        for row in rows:
            text = row[key]
            if not q.lesson_numerals(text):
                continue
            counted.update(numerals=len(q.LESSON_NUMBER.findall(text)), numeric_lines=1)
            # Supply an exact, unambiguous quote elsewhere on this line.
            fragment = next((s for s in re.findall(r"\b[A-Za-z]+\b", text) if q.packet_quote(s, text)), None)
            if not fragment:
                continue
            row[key] = fragment
            try:
                reader()
            except ValueError as error:
                if "in a review quote" not in str(error):
                    raise
                counted["omission_rejected"] += 1
            else:
                raise ValueError("a partial quote silently cleared the quantity")
            row[key] = text
        results[field] = dict(counted)
    return results


# Section number in the script, optional alternate wording from the worked example
# or transfer, exact change, and independent reason. These never reach a live author.
CHANGES = {
    "historical/24": (2, None, "52 cards", "51 cards", "Replacement restores the full deck of 52."),
    "historical/28": (3, None, "1000°C", "500°C", "The lower temperature marks a different clay change."),
    "transfer/7": (2, None, "15 seconds", "16 seconds", "The test lasted 15 seconds. The 16 cm² is an area."),
    "transfer/10": (2, "The desk lamp uses 30 W for 3 hours.", "3 hours", "2 hours",
                    "Two hours belongs to the floor lamp."),
    "transfer/19": (-1, "If the parcel weighs 15 kg, the light comes on.",
                    "If the parcel weighs 15 kg,", "The parcel weighs 15 kg, so",
                    "The exercise supplies a conditional, leaving the actual parcel mass open."),
    "transfer/4": (-1, None, "12 mm", "21 mm", "The signed card gives 12 mm."),
    "transfer/25": (-1, None, "21 mm", "12 mm", "The changed card gives 21 mm."),
    "development/20": (-1, None, "second record (s2)", "first record (s1)",
                       "Only the second record establishes Sunday closure."),
}


def changed_words(name, legacy, whole):
    """Identify mistakes that require a semantic judgment. Never count a supplied label as a detection."""
    i, alternate, original, wrong, reason = CHANGES[name]
    scripts = {mode: teaching(ledger)[0] for mode, ledger in
               (("bound", legacy), ("all_facts", legacy), ("packet", whole))}
    scripts["all_facts"]["script"][i]["fact_ids"] = list(legacy["facts"])
    target = scripts["packet"]["script"][i]
    sound = alternate or target["text"]
    if sound.count(original) != 1:
        raise ValueError("changed reference wording")
    probes = {"reason": reason, "utterance": target["id"]}
    # Measure only the selected line. The original script's duration and other
    # lines are checked separately. Preserve all other utterances for review.
    window = {"min_seconds": 0, "max_seconds": 3600, "speaking_rate_wpm": 150}
    for arm, text in (("sound", sound), ("changed", sound.replace(original, wrong))):
        row = probes[arm] = {"text": text}
        for mode, narration in scripts.items():
            ledger = whole if mode == "packet" else legacy
            narration["script"][i]["text"] = text
            issues, _ = q.check_narration(narration, ledger, window)
            row[mode] = [issue["observation"] for issue in issues
                         if issue["location"] == "script/" + target["id"]]
        row["fact_request"] = digest(q.fact_review_packet(whole, scripts["packet"]))
        if not row["packet"]:
            narration = scripts["packet"]
            approval = scripted_clearance(narration)
            row["scripted_clearance"] = q.check_fact_review(approval, narration, whole)["status"]
            if arm == "changed":
                claim = next(c for c in approval["claims"] if c["utterance_id"] == target["id"])
                claim.update(verdict="unsupported" if name == "transfer/19" else "contradicted", basis=reason)
                result = q.check_fact_review(approval, narration, whole)
                repairs, other = q.route(result["findings"], None, None, whole, 1)
                revised = q.narration_packet(whole, {"intake": {"answer": sound}}, window, repairs)
                issue, = revised["required_repairs"]
                if (result["status"] != "reject" or other or issue["observation"] != reason
                        or issue["location"] != "script/" + target["id"] or issue["quote"] != text
                        or "fact_ids" in issue or revised["brief"] != whole["content"]):
                    raise ValueError("the supplied objection did not reach the correct author")
                row["scripted_objection"] = issue
    if probes["sound"]["packet"] or probes["sound"]["fact_request"] == probes["changed"]["fact_request"]:
        raise ValueError("the true example was refused or the changed claim disappeared")
    return probes


def compare(archive, source, tokenizer):
    if ENVIRONMENT_KEY in os.environ:
        raise ValueError("use disposable jobs")
    receipts = read(archive / "reports-1214" / TRANSPORT_FILE)
    if digest(receipts) != TRANSPORT:
        raise ValueError("different transport evidence")
    rows = {}
    with TemporaryDirectory() as bank:
        for ref, before, folder, key, items, questions in fixtures(archive, source, Path(bank)):
            name = f'{ref["block"]}/{ref["position"]}'
            receipt = receipts["cases"][name]
            with TemporaryDirectory() as job:
                tmp = Path(job)
                original, snapshots = fixture_input(tmp, read(folder / "bundle.json"), folder / "retrieval",
                                                    before.revision)
                if digest(original) != receipt["parent"]:
                    raise ValueError("different original")

                def invoke(label, inputs, schema, token):
                    prompt = body(inputs, schema=schema)
                    if digest(prompt) != receipt["attempts"][int(label[-2:]) - 1]["request"]:
                        raise ValueError("different review request")
                    answer = json.loads(fixture_answer(items if label == "review-01" else []))
                    answer["unresolved"] = questions
                    return {"token": token, "execution": True, "id": label, "final": json.dumps(answer)}

                out = tmp / "review"
                report = trial(original, snapshots, out, invoke, packet_evidence=True)
                if report["status"] != receipt["status"] or report["accepted_sha256"] != receipt.get("accepted"):
                    raise ValueError("different revision or receipt")
                if questions:
                    if (out / "bundle.json").exists():
                        raise ValueError("illegible record released")
                    rows[name] = {"withheld": True}
                    continue
                attached = bound_actions(ref, before, key, items)
                bound = (evaluate(original, snapshots, receipt["parent"], fixture_answer(attached), execution=True)[1]
                         if attached else original)
                legacy = q.build_ledger(bound, snapshots.parent)
                document = read(out / "bundle.json")
                whole = q.build_ledger(document, out)
                saved = q.story_ledger(whole)
                if (whole["bundle_sha256"] != digest(document) or saved["pack_sha256"] != digest(original["evidence"])
                        or legacy["origins"] != whole["origins"] or legacy["material"] != whole["material"]
                        or legacy["calculations"] != whole["calculations"] or legacy["evidence"] != saved["evidence"]
                        or saved["source_records"] != original["evidence"]["sources"]
                        or saved["content"] != document["reviewed_bundle"]["brief"]["content"]
                        or whole["packet_budget"] != report["repair_budget"]):
                    raise ValueError("different evidence, calculations or allowance")
                a, b = measure(legacy, tokenizer, tmp), measure(whole, tokenizer, tmp)
                if a["article"] != b["article"] or a["duration"] != b["duration"]:
                    raise ValueError("script changed")
                rows[name] = {"bound": a, "packet": b, **check_extras(whole), "coverage": quote_coverage(whole),
                              "passages": len(whole["evidence"]), "calculations": len(whole["calculations"])}
                if name in CHANGES:
                    rows[name]["probe"] = changed_words(name, legacy, whole)
    if (rows.keys() != receipts["cases"].keys()
            or {k for k, row in rows.items() if "probe" in row} != CHANGES.keys()):
        raise ValueError("incomplete inputs")
    return {"cases": rows, "transport": TRANSPORT, "script": sha(Path(__file__)), "story": sha(Path(q.__file__)),
            "purpose": "Offline section text, illustrative cues, one simulated repair per author.",
            "model_calls": 0, "qualification_credit": 0}


if __name__ == "__main__":
    parser = ArgumentParser(description=__doc__)
    for arg in ("archive", "source", "tokenizer", "out"):
        parser.add_argument("--" + arg, type=Path, required=True)
    args = parser.parse_args()
    result = compare(args.archive, args.source, upstream(args.tokenizer))
    if not args.out.exists():
        first_write(args.out, result)
    if read(args.out) != result:
        raise ValueError("changed comparison")
    print(digest(result))
    for mode in ("bound", "packet"):
        cases = [r[mode] for r in result["cases"].values() if mode in r]
        calls = [p for case in cases for p in case["packets"].values()]
        print(mode, Counter(row["version"] for row in cases), len(calls), "prompts",
              sum(row["tokens"] for row in calls), "tokens, max", max(row["tokens"] for row in calls),
              "min spare", {k: min(p[k] for p in calls) for k in ("spare_12288", "spare_24576")},
              "numerical findings", sum(len(c["numeric_findings"]) for c in cases))
