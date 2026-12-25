#!/usr/bin/env python3
"""Qualify the brief-to-story stage without rendering or synthesizing media.

The pipeline keeps the accepted brief's fact/citation ledger, reconstructs the
brief's answer at intake, authors narration and visible cues in separate model
calls, reviews each version independently, and routes every finding to the
component that owns it. No image, audio or video stage runs here.
"""
from argparse import ArgumentParser
from copy import deepcopy
from pathlib import Path
import json
import math
import os
import re
import time

from briefgen.contracts import (
    ID,
    IDS,
    TEXT,
    check_brief,
    check_equation,
    choices,
    digest,
    index,
    obj,
    read,
    save,
    seq,
    stated_percentages,
    validate,
    verify_snapshots,
    verify_teaching_order,
)
from briefgen.runtime import Calls, sha
from briefgen.repair_budget import ENVIRONMENT_KEY, LIMIT, claim, repair_limit
from researched_story import observed_arithmetic, validate_cue_sequence

HOME = Path.home()
ROOT = Path(__file__).resolve().parent
SKILLS = ROOT / "skills/story-qualification"
WRITER_SKILLS = ROOT / "skills/researched-writer"
SIGNATURES = read(ROOT / "signatures.json")
MAX_REPAIRS = LIMIT
BENCHMARK_WINDOW = (35, 75)
PAUSE = {"type": "integer", "minimum": 0, "maximum": 2000}
SOFT_TEXT = {"type": "string", "maxLength": 3000}
VISUAL_KINDS = ("shapes", "meters", "ray-paths", "shadow-bands")
COVERAGE_NAMES = ("introduction", "explanation", "steps", "example", "comparison",
                  "assumptions", "conclusion", "transfer", "terms", "audience", "duration")

UTTERANCE = obj(id=ID, text=TEXT, fact_ids=seq(ID), pause_after_ms=PAUSE)
NARRATION = obj(title=TEXT, voice_direction=TEXT, script=seq(UTTERANCE, 3, 13))
CUE = obj(id=ID, utterance_id=ID, phrase=TEXT, description=TEXT,
          relationship_ids=seq(ID), visual_kind=choices(*VISUAL_KINDS))
CUES = obj(beats=seq(CUE, 3, 24))
TEACHING = obj(answer=TEXT, gap={"type": ["string", "null"]})
COMPLETE = obj(status=choices("complete", "incomplete"), reason=TEXT)

REVIEW_FINDING = obj(
    kind=choices("unsupported", "contradicted", "missing_citation", "out_of_scope",
                 "numeric", "unclear", "incorrect", "padding", "omitted", "misaligned",
                 "missing_visual", "missing_step", "missing_evidence", "capability"),
    location=TEXT,
    quote=TEXT,
    observation=TEXT,
    correction=TEXT,
    fact_ids=seq(ID, 0, 8),
)
FACT_CLAIM = obj(utterance_id=ID, quote=TEXT, fact_ids=seq(ID),
                 verdict=choices("supported", "unsupported", "contradicted", "out_of_scope"),
                 basis=TEXT)
FACT_REVIEW = obj(claims=seq(FACT_CLAIM, 1, 60), findings=seq(REVIEW_FINDING, 0, 12))

COVERAGE = obj(requirement=choices(*COVERAGE_NAMES),
               status=choices("covered", "partial", "missing", "not_applicable"),
               quote=SOFT_TEXT, basis=TEXT)
PROSE_CLAIM = obj(location=TEXT, quote=TEXT,
                  verdict=choices("clear", "unclear", "incorrect", "padding", "omitted", "out_of_scope"),
                  basis=TEXT)
PROSE_REVIEW = obj(coverage=seq(COVERAGE, 8, 12), claims=seq(PROSE_CLAIM, 0, 40),
                   findings=seq(REVIEW_FINDING, 0, 12))

CUE_CHECK = obj(beat_id=ID, cue_quote=TEXT, description_quote=TEXT, relationship_ids=seq(ID),
                verdict=choices("supported", "unclear", "missing", "misaligned"), basis=TEXT)
REL_COVERAGE = obj(relationship_id=ID, beat_ids=seq(ID),
                   status=choices("covered", "partial", "missing"), basis=TEXT)
CUE_REVIEW = obj(checks=seq(CUE_CHECK, 3, 24), coverage=seq(REL_COVERAGE, 0, 8),
                 findings=seq(REVIEW_FINDING, 0, 12))

AUDIT_FINDING = obj(kind=choices("fidelity", "reasoning", "clarity", "duration", "cues", "scope", "other"),
                    location=TEXT, quote=TEXT, observation=TEXT, consequence=TEXT)
AUDIT = obj(verdict=choices("accept", "reject"), findings=seq(AUDIT_FINDING, 0, 10))


class Stop(Exception):
    def __init__(self, status, reason, *, findings=None, diagnosis=None):
        super().__init__(reason)
        self.status = status
        self.reason = reason
        self.findings = findings or []
        self.diagnosis = diagnosis or status


class ReviewError(Exception):
    """A review response stayed invalid after one targeted correction call."""


def folded(text):
    text = (text.replace("’", "'").replace("‘", "'")
                .replace("“", '"').replace("”", '"'))
    return re.sub(r"\s+", " ", text).strip().casefold()


def quote_in(quote, text):
    quote = (quote or "").strip()
    return (bool(quote) and "..." not in quote and "…" not in quote
            and folded(quote) in folded(text))


def cue_words(text):
    return re.findall(r"\b[\w'-]+\b", text.casefold())


def word_count(text):
    return len(re.findall(r"[a-z0-9]+(?:'[a-z]+)?", text.replace("’", "'").lower()))


def numeric_tokens(text):
    pattern = r"(?<![\w.])[-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?![\w]|\.[0-9])"
    return {token.replace(",", "").replace("−", "-") for token in re.findall(pattern, text)}


def estimate_duration(script, rate):
    if rate <= 0:
        raise ValueError("speaking rate must be positive")
    words = sum(word_count(row["text"]) for row in script)
    pauses = sum(row.get("pause_after_ms", 0) for row in script) / 1000
    return round(words / rate * 60 + pauses, 2), words


def duration_budget(delivery, rate, minimum=None, maximum=None):
    if rate <= 0:
        raise ValueError("speaking rate must be positive")
    requested_min = int(minimum if minimum is not None else delivery.get("min_seconds") or 30)
    requested_max = int(maximum if maximum is not None else delivery.get("max_seconds") or 300)
    min_seconds = max(30, requested_min)
    max_seconds = min(300, requested_max)
    if min_seconds >= max_seconds:
        raise ValueError("duration window must have min_seconds < max_seconds within 30..300")
    return {
        "min_seconds": min_seconds,
        "max_seconds": max_seconds,
        "words_without_pauses": [math.ceil(min_seconds * rate / 60),
                                 math.floor(max_seconds * rate / 60)],
        "speaking_rate_wpm": rate,
        "requested_min_seconds": requested_min,
        "requested_max_seconds": requested_max,
        "clamped": min_seconds != requested_min or max_seconds != requested_max,
    }


def finding(kind, location, quote, observation, correction, fact_ids=None, *, owner=None, source=None):
    return {"kind": kind, "location": location, "quote": quote, "observation": observation,
            "correction": correction, "fact_ids": fact_ids or [],
            **({"owner": owner} if owner else {}), **({"source": source} if source else {})}


def signature_config(name, visual_signature=None):
    if name not in SIGNATURES:
        raise ValueError(f"unknown visual signature {name!r}; available: {', '.join(SIGNATURES)}")
    item = {"name": name, **SIGNATURES[name]}
    if visual_signature:
        item["visual_signature"] = visual_signature
    return item


def safe_sha(path):
    return sha(Path(path)) if Path(path).is_file() else None


def skill_hashes():
    names = ("narration.md", "cues.md", "review-facts.md", "review-prose.md",
             "review-cues.md", "verify-gap.md", "audit.md")
    return {name: safe_sha(SKILLS / name) for name in names}


def build_ledger(bundle, directory):
    from briefgen.educational_quality import check_bundle

    check_bundle(bundle)
    request, pack, brief = (bundle[name] for name in ("request", "evidence", "brief"))
    statements = {}
    if bundle.get("schema_version") == "BriefBundle/2":
        from briefgen.review_bundle import bind
        revision = bind(bundle, directory / "retrieval")
        statements["claim_support"] = revision.local_claims()
        # A supporting fact still permits the ordinary example and transfer.
        # A locally sourced sentence requires its own reference, even there.
        statements["native_text"] = {
            section: " ".join(target.value for loc, target in revision.targets.items()
                              if loc.startswith(section + "/") and loc not in revision.local)
            for section in ("example", "transfer")}
    elif bundle.get("schema_version") == "BriefBundle/1" and "claim_citations" not in bundle:
        check_brief(request, pack, brief, mechanical_only=True)
        verify_snapshots(pack, directory / "retrieval")
    else:
        raise ValueError("unknown or inconsistent brief bundle version")
    if digest(bundle["assignment"]) != pack["assignment_sha256"]:
        raise ValueError("evidence pack does not bind to the approved assignment")
    content = brief["content"]
    passages, sources = index(pack["passages"]), index(pack["sources"])
    facts = index(content["facts"])
    sections = [content["introduction"], *content["steps"], content["conclusion"]]
    section_ids = [row["id"] for row in sections]
    if len(set(section_ids)) != len(section_ids):
        raise ValueError("duplicate teaching section IDs")
    verify_teaching_order(sections, facts)
    approved_material = {row["id"]: row["text"] for row in pack["material"]
                         if row["status"] in {"approved", "hypothetical"}}
    calculations = index(content["derivations"])
    origins = {**{key: row["quote"] for key, row in passages.items()}, **approved_material,
               **{key: f"{row['expression']} = {row['result']}" for key, row in calculations.items()}}
    requirements = index(bundle["assignment"]["requirements"])

    findings = []
    citations = {}
    for fid, row in facts.items():
        missing = set(row["evidence_ids"]) - origins.keys()
        if missing:
            raise ValueError(f"{fid}: unknown evidence IDs: {', '.join(sorted(missing))}")
        if any(key in calculations for key in row["evidence_ids"]):
            operands = set().union(*(calculations[key]["operands"] for key in row["evidence_ids"]
                                     if key in calculations))
            if operands - origins.keys():
                raise ValueError(f"{fid}: a cited derivation has an unknown operand")
        if set(row["requirements"]) - requirements.keys():
            raise ValueError(f"{fid}: unknown assignment requirement")
        citations[fid] = list(row["evidence_ids"])
    for row in sections:
        if set(row["fact_ids"]) - facts.keys():
            raise ValueError(f"{row['id']}: unknown fact ID")
    for term in content["terms"]:
        if term["first_step"] not in section_ids:
            raise ValueError(f"term {term['term']!r}: first_step is not a teaching section")
        if set(term["fact_ids"]) - facts.keys():
            raise ValueError(f"term {term['term']!r}: unknown fact ID")
    if content["example"]:
        example = content["example"]
        if set(example["origin"]) - origins.keys():
            raise ValueError("example cites an unknown origin")
        if set(example["steps"]) - set(section_ids):
            raise ValueError("example cites an unknown teaching step")
    if content["transfer"] and set(content["transfer"]["fact_ids"]) - facts.keys():
        raise ValueError("transfer cites an unknown fact")
    for row in content["visible_relationships"]:
        if set(row["fact_ids"]) - facts.keys():
            raise ValueError(f"{row['id']}: unknown fact ID in a visible relationship")
    for row in content["derivations"]:
        if set(row["operands"]) - origins.keys():
            raise ValueError(f"{row['id']}: unknown derivation operand")
        try:
            check_equation(row["expression"], row["result"], allow_powers=True)
        except ValueError as error:
            findings.append(finding("numeric", f"brief/derivations/{row['id']}", row["expression"],
                                    str(error), "Correct the derivation in the brief."))
    return {
        "request": request,
        "content": content,
        "facts": facts,
        "sections": sections,
        "section_ids": section_ids,
        "terms": content["terms"],
        "example": content["example"],
        "transfer": content["transfer"],
        "relationships": index(content["visible_relationships"]),
        "derivations": content["derivations"],
        "calculations": calculations,
        "citations": citations,
        **statements,
        "evidence": {key: row["quote"] for key, row in passages.items()},
        "sources": {key: row["publisher"] for key, row in sources.items()},
        "passage_sources": {key: sources[row["source_id"]]["publisher"] for key, row in passages.items()},
        "origins": origins,
        "approved_material": approved_material,
        "requirements": requirements,
        "bundle_sha256": digest(bundle),
        "brief_sha256": digest(brief),
        "pack_sha256": digest(pack),
        "findings": findings,
    }


def allowed_numbers(ledger, fact_ids, locations=()):
    allowed = set()
    cited = set()
    for location in locations:
        # Allow the number in this statement, not other figures in a linked source.
        allowed |= numeric_tokens(ledger["claim_support"][location]["text"])
    for fid in fact_ids:
        row = ledger["facts"][fid]
        allowed |= numeric_tokens(row["proposition"])
        cited |= set(row["evidence_ids"])
    for calc_id in cited:
        row = ledger["calculations"].get(calc_id)
        if row:
            allowed |= numeric_tokens(row["expression"]) | numeric_tokens(row["result"])

    def section_numbers(section, fields):
        if "native_text" in ledger:
            return numeric_tokens(ledger["native_text"][section])
        return numeric_tokens(" ".join(ledger[section].get(key, "") for key in fields))

    if ledger["example"] and cited.intersection(ledger["example"]["origin"]):
        allowed |= section_numbers("example", ("scenario", "assumptions", "result", "limits"))
    if ledger["transfer"] and set(fact_ids) & set(ledger["transfer"]["fact_ids"]):
        allowed |= section_numbers("transfer", ("question", "answer", "reasoning"))
    return allowed


def call_validated(call, name, skill, packet, schema, tokens, out, retries=2):
    errors = []
    for attempt in range(retries):
        used = name if not attempt else f"{name}-retry{attempt}"
        try:
            return call(used, skill, packet, schema, tokens), used
        except Exception as error:  # retain the failed transaction, then try a fresh one
            errors.append({"call": used, "error": str(error)})
            save(out / f"{name}-call-error-{attempt}.json",
                 {"call": used, "error": str(error), "packet_sha256": digest(packet)})
    raise RuntimeError(f"{name}: model call failed after {retries} attempts: {errors[-1]['error']}")


def intake(call, out, ledger, state):
    content = ledger["content"]
    teaching = {
        "question": ledger["request"]["question"],
        "brief": {
            "premises": [row["proposition"] for row in content["facts"]],
            "introduction": content["introduction"]["explanation"],
            "explanation": [row["explanation"] for row in content["steps"]],
            "conclusion": content["conclusion"]["explanation"],
            "example": content["example"],
            "transfer": content["transfer"],
        },
    }
    answer, answer_call = call_validated(
        call, "intake-answer", WRITER_SKILLS / "v9/check-teaching.md", teaching, TEACHING, 800, out)
    complete, complete_call = call_validated(
        call, "intake-complete", WRITER_SKILLS / "v9/check-answer.md",
        {"question": ledger["request"]["question"], "answer": answer["answer"]}, COMPLETE, 320, out)
    bound = ("facts", "sections", "terms", "example", "transfer", "relationships", "citations", "brief_sha256")
    if "claim_support" in ledger:
        bound += ("claim_support",)
    state["intake"] = {"answer": answer["answer"], "gap": answer["gap"],
                       "completeness": complete, "calls": [answer_call, complete_call],
                       "ledger_sha256": digest({key: ledger[key] for key in bound})}
    save(out / "intake.json", state["intake"])
    findings = []
    if answer["gap"]:
        findings.append(finding("missing_step", "brief", answer["gap"],
                                answer["gap"], "Supply the missing reasoning in the brief."))
    if complete["status"] != "complete":
        findings.append(finding("missing_step", "brief", complete["reason"],
                                complete["reason"], "Supply the missing answer in the brief."))
    if findings:
        raise Stop("reviewer_error", "story intake could not recover the brief's answer",
                   findings=findings, diagnosis="intake-reviewer")


def bind_locations(item, locations):
    if locations:
        item["properties"]["claim_locations"] = seq(choices(*sorted(locations)), 0, len(locations))
        item["required"].append("claim_locations")


def bound_narration_schema(fact_ids, locations=()):
    schema = deepcopy(NARRATION)
    row = schema["properties"]["script"]["items"]
    row["properties"]["fact_ids"] = seq(choices(*fact_ids)) if fact_ids else seq(ID)
    bind_locations(row, locations)
    return schema


def fact_review_schema(ledger):
    schema = deepcopy(FACT_REVIEW)
    for field in ("claims", "findings"):
        bind_locations(schema["properties"][field]["items"], ledger.get("claim_support"))
    return schema


def statement_context(ledger):
    """Keep citation boundaries while sending every original source once, including continuations."""
    if "claim_support" not in ledger:
        return {}
    return {"request": ledger["request"], "brief": ledger["content"],
            "claim_support": ledger["claim_support"],
            "evidence_index": {key: {"publisher": ledger["passage_sources"][key], "quote": quote}
                               for key, quote in ledger["evidence"].items()}}


def story_ledger(ledger):
    """The same projection is reconstructed from the original bundle during the independent audit."""
    content = ledger["content"]
    saved = {key: ledger[key] for key in ("brief_sha256", "bundle_sha256", "citations", "evidence",
                                           "terms", "example", "transfer", "derivations", "calculations")}
    saved.update(facts=[{k: row[k] for k in ("id", "proposition", "scope", "evidence_ids")}
                        for row in content["facts"]],
                 sections=[{"id": row["id"], "fact_ids": row["fact_ids"]} for row in ledger["sections"]],
                 visible_relationships=content["visible_relationships"])
    if "claim_support" in ledger:
        saved["claim_support"] = ledger["claim_support"]
        saved["material"] = [item for item in ledger["request"]["material"]
                             if item["id"] in ledger["approved_material"]]
    return saved


def cue_limit(duration):
    """Longer stories may need more visible advances; short stories stay sparse."""
    return max(10, min(24, round(duration["max_seconds"] / 6)))


def bound_cues_schema(relationship_ids, limit):
    schema = deepcopy(CUES)
    schema["properties"]["beats"]["maxItems"] = limit
    if relationship_ids:
        schema["properties"]["beats"]["items"]["properties"]["relationship_ids"] = seq(choices(*relationship_ids))
    else:
        schema["properties"]["beats"]["items"]["properties"]["relationship_ids"] = {
            "type": "array", "items": {"type": "string"}, "maxItems": 0}
    return schema


def narration_packet(ledger, state, duration, repairs):
    return {
        "request": ledger["request"],
        "brief": ledger["content"],
        **statement_context(ledger),
        "intake": {"answer": state["intake"]["answer"]},
        "duration": duration,
        "required_repairs": repairs,
    }


def check_narration(narration, ledger, duration):
    validate(bound_narration_schema((), ledger.get("claim_support")), narration)
    script = {row["id"]: row for row in narration["script"]}
    if len(script) != len(narration["script"]):
        raise ValueError("duplicate utterance ID")
    findings = []
    cited = set()
    for row in narration["script"]:
        if set(row["fact_ids"]) - ledger["facts"].keys():
            findings.append(finding("missing_evidence", f"script/{row['id']}", row["text"],
                                    "The utterance cites an undefined fact.",
                                    "Cite only facts from the approved brief.", owner="narration",
                                    source="python"))
            continue
        cited |= set(row["fact_ids"])
        allowed = allowed_numbers(ledger, row["fact_ids"], row.get("claim_locations", ()))
        extra = numeric_tokens(row["text"]) - allowed
        if extra:
            findings.append(finding(
                "numeric", f"script/{row['id']}", row["text"],
                "Unsupported numeral(s): " + ", ".join(sorted(extra)) + ".",
                "Use only numerals supported by the utterance's citations.",
                row["fact_ids"], owner="narration", source="python"))
        for row_check in stated_percentages(row["text"]):
            if not row_check["valid"]:
                findings.append(finding("numeric", f"script/{row['id']}", row["text"],
                                        "The stated percentage does not match its operands.",
                                        "Recompute the percentage exactly.", row["fact_ids"],
                                        owner="narration", source="python"))
        for row_check in observed_arithmetic(row["text"]):
            if not row_check["correct"]:
                findings.append(finding("numeric", f"script/{row['id']}", row["text"],
                                        f"The stated result for {row_check['shown']} is wrong.",
                                        "Recompute the arithmetic exactly.", row["fact_ids"],
                                        owner="narration", source="python"))
    estimate, words = estimate_duration(narration["script"], duration["speaking_rate_wpm"])
    if not duration["min_seconds"] <= estimate <= duration["max_seconds"]:
        direction = "under" if estimate < duration["min_seconds"] else "over"
        correction = (
            "Develop a necessary step, comparison or example already in the brief. "
            "Keep pauses natural; do not pad with repetition or filler."
            if direction == "under" else
            "Remove repetition and streamline wording. Keep each necessary premise, "
            "qualification and conclusion."
        )
        findings.append(finding(
            "unclear", "script", narration["script"][0]["text"],
            f"The estimated duration is {estimate:.1f}s, {direction} the "
            f"{duration['min_seconds']}..{duration['max_seconds']}s window at "
            f"{duration['speaking_rate_wpm']} words/minute ({words} words).",
            correction,
            owner="narration", source="python"))
    return findings, {"estimated_seconds": estimate, "words": words, "cited_facts": sorted(cited)}


def author_narration(call, out, ledger, state, duration, revision, repairs, previous=None):
    packet = narration_packet(ledger, state, duration, repairs)
    if repairs:
        packet["previous_narration"] = previous
    narration, used = call_validated(
        call, f"author-narration-{revision:02d}", SKILLS / "narration.md", packet,
        bound_narration_schema(ledger["facts"].keys(), ledger.get("claim_support")), 4200, out)
    save(out / f"narration-{revision:02d}.json", narration)
    return narration, used


def author_cues(call, out, ledger, narration, duration, revision, repairs, previous=None):
    estimate, words = estimate_duration(narration["script"], duration["speaking_rate_wpm"])
    packet = {
        "request": ledger["request"],
        "relationships": ledger["content"]["visible_relationships"],
        **statement_context(ledger),
        "script": narration["script"],
        "duration": {**duration, "estimated_seconds": estimate, "words": words},
        "beat_limit": cue_limit(duration),
        "required_repairs": repairs,
    }
    if repairs and previous is not None:
        packet["previous_cues"] = previous
    limit = packet["beat_limit"]
    cues, used = call_validated(
        call, f"author-cues-{revision:02d}", SKILLS / "cues.md", packet,
        bound_cues_schema(ledger["relationships"].keys(), limit), max(3000, 210 * limit), out)
    save(out / f"cues-{revision:02d}.json", cues)
    return cues, used


def check_cues(cues, narration, ledger, duration):
    validate(CUES, cues)
    script = index(narration["script"])
    beats = cues["beats"]
    if len({row["id"] for row in beats}) != len(beats):
        raise ValueError("duplicate beat ID")
    findings = []
    if len(beats) > cue_limit(duration):
        findings.append(finding("misaligned", "beats", beats[0]["phrase"],
                                f"The beat plan has {len(beats)} beats; this window allows at most "
                                f"{cue_limit(duration)}.",
                                "Merge or remove beats that repeat the same visible advance.",
                                owner="cues", source="python"))
    previous = None
    for position, beat in enumerate(beats):
        if beat["utterance_id"] not in script:
            raise ValueError(f"{beat['id']}: unknown utterance")
        words = cue_words(beat["phrase"])
        line = cue_words(script[beat["utterance_id"]]["text"])
        occurrences = [offset for offset in range(len(line))
                       if line[offset:offset + len(words)] == words]
        if position == 0:
            if (beat["utterance_id"] != narration["script"][0]["id"] or not occurrences
                    or occurrences[0] != 0 or len(words) > 6):
                findings.append(finding("misaligned", f"beats/{beat['id']}", beat["phrase"],
                                        "The opening beat must start at the first spoken words in six words or fewer.",
                                        "Open on the first utterance at its beginning.",
                                        owner="cues", source="python"))
            place = (0, -1)
        else:
            if len(words) < 2 or len(words) > 6 or len(occurrences) != 1:
                findings.append(finding("misaligned", f"beats/{beat['id']}", beat["phrase"],
                                        "The cue must be a two-to-six-word phrase that occurs exactly once.",
                                        "Copy a unique phrase from the named utterance.", owner="cues",
                                        source="python"))
                place = (list(script).index(beat["utterance_id"]), -1)
            else:
                place = (list(script).index(beat["utterance_id"]), occurrences[0])
        if previous is not None and place <= previous:
            findings.append(finding("misaligned", f"beats/{beat['id']}", beat["phrase"],
                                    "The visual cue does not advance past the previous beat.",
                                    "Move the cue later in the script.", owner="cues", source="python"))
        previous = place
        if set(beat["relationship_ids"]) - ledger["relationships"].keys():
            findings.append(finding("missing_visual", f"beats/{beat['id']}", beat["description"],
                                    "The beat cites an undefined visible relationship.",
                                    "Use only approved relationship IDs.", owner="cues", source="python"))
    try:
        validate_cue_sequence(script, index(beats))
    except ValueError as error:
        findings.append(finding("misaligned", "beats", beats[0]["phrase"], str(error),
                                "Repair the cue order and uniqueness.", owner="cues", source="python"))
    shown = {key for beat in beats for key in beat["relationship_ids"]}
    missing = ledger["relationships"].keys() - shown
    for relationship_id in sorted(missing):
        description = ledger["relationships"][relationship_id]["description"]
        findings.append(finding("missing_visual", f"relationships/{relationship_id}", description,
                                "The approved visible relationship has no authored beat.",
                                "Add a beat that establishes this relationship.", owner="cues",
                                source="python"))
    return findings, {"covered_relationships": sorted(shown),
                      "missing_relationships": sorted(missing)}


def fact_review_packet(ledger, narration):
    if "claim_support" in ledger:
        return {**statement_context(ledger), "script": [
            {key: row[key] for key in ("id", "text", "fact_ids", "claim_locations")}
            for row in narration["script"]]}
    facts = {}
    for fid, row in ledger["facts"].items():
        facts[fid] = {
            "proposition": row["proposition"],
            "scope": row["scope"],
            "evidence_ids": row["evidence_ids"],
            "evidence": [{"id": key, "quote": ledger["evidence"].get(key, ledger["origins"][key])}
                         for key in row["evidence_ids"] if key in ledger["origins"]],
        }
    evidence_index = {
        key: {"publisher": ledger["passage_sources"].get(key, ""),
              "quote": (quote[:280] + "…") if len(quote) > 280 else quote}
        for key, quote in ledger["evidence"].items()
    }
    evidence_index.update({key: {"publisher": "approved material", "quote": text}
                           for key, text in ledger["approved_material"].items()})
    evidence_index.update({key: {"publisher": "derivation",
                                 "quote": f"{row['expression']} = {row['result']}"}
                           for key, row in ledger["calculations"].items()})
    return {
        "question": ledger["request"]["question"],
        "audience": ledger["request"]["audience"],
        "facts": facts,
        "evidence_index": evidence_index,
        "example": ledger["example"],
        "transfer": ledger["transfer"],
        "derivations": ledger["derivations"],
        "script": [{"id": row["id"], "text": row["text"], "fact_ids": row["fact_ids"]}
                   for row in narration["script"]],
    }


def prose_review_packet(ledger, narration, state, duration, estimate, words):
    return {
        "request": ledger["request"],
        "brief": {
            "facts": [{"id": row["id"], "proposition": row["proposition"], "scope": row["scope"]}
                      for row in ledger["content"]["facts"]],
            "terms": ledger["terms"],
            "introduction": ledger["content"]["introduction"],
            "steps": ledger["content"]["steps"],
            "conclusion": ledger["content"]["conclusion"],
            "example": ledger["example"],
            "transfer": ledger["transfer"],
            "derivations": ledger["derivations"],
            "visible_relationships": ledger["content"]["visible_relationships"],
        },
        **statement_context(ledger),
        "intake": {"answer": state["intake"]["answer"]},
        "script": narration["script"],
        "duration": {**duration, "estimated_seconds": estimate, "words": words},
    }


def cue_review_packet(ledger, narration, cues, duration):
    fields = ("id", "text", "fact_ids", "claim_locations") if "claim_support" in ledger else ("id", "text")
    return {
        "request": ledger["request"],
        "relationships": ledger["content"]["visible_relationships"],
        **statement_context(ledger),
        "script": [{key: row[key] for key in fields} for row in narration["script"]],
        "beats": cues["beats"],
        "duration": duration,
    }


def brief_text(ledger):
    content = ledger["content"]
    parts = [row["proposition"] for row in ledger["facts"].values()]
    parts.extend([content["introduction"]["explanation"],
                  *[row["explanation"] for row in content["steps"]],
                  content["conclusion"]["explanation"]])
    parts.extend(row["definition"] for row in content["terms"])
    parts.extend(row["description"] for row in content.get("visible_relationships", []))
    parts.extend(f"{row['expression']} = {row['result']}" for row in ledger["derivations"])
    if content["example"]:
        parts.extend(content["example"][key] for key in ("scenario", "assumptions", "result", "limits"))
    if content["transfer"]:
        parts.extend(content["transfer"][key] for key in ("question", "answer", "reasoning"))
    return "\n".join(parts)


def check_fact_review(review, narration, ledger):
    validate(fact_review_schema(ledger), review)
    script = index(narration["script"])
    claims = review["claims"]
    covered = {row["utterance_id"] for row in claims}
    if covered != script.keys():
        raise ValueError("fact review must cover every utterance")
    findings = list(review["findings"])
    unseen = {uid: set(row.get("claim_locations", ())) for uid, row in script.items()}
    for claim in claims:
        line = script[claim["utterance_id"]]["text"]
        if not quote_in(claim["quote"], line):
            raise ValueError(f"fact claim quote is not exact: {claim['quote']!r}")
        if set(claim["fact_ids"]) - set(script[claim["utterance_id"]]["fact_ids"]):
            raise ValueError("fact claim silently widens the utterance's citations")
        if set(claim.get("claim_locations", ())) - set(script[claim["utterance_id"]].get("claim_locations", ())):
            raise ValueError("fact claim silently widens the utterance's statement citations")
        unseen[claim["utterance_id"]].difference_update(claim.get("claim_locations", ()))
        if claim["verdict"] != "supported":
            matching = [row for row in findings if row["location"] == f"script/{claim['utterance_id']}"]
            if not matching:
                findings.append(finding("unsupported", f"script/{claim['utterance_id']}", claim["quote"],
                                        claim["basis"], "Revise the utterance to match its cited facts.",
                                        claim["fact_ids"], owner="narration", source="review"))
                if "claim_locations" in claim:
                    findings[-1]["claim_locations"] = claim["claim_locations"]
    if not findings and any(unseen.values()):
        raise ValueError("spoken review omitted a statement citation from its claims")
    for row in findings:
        if not row["location"].startswith("script/"):
            raise ValueError(f"fact finding has an invalid location: {row['location']}")
        uid = row["location"].split("/", 1)[1]
        if uid not in script or not quote_in(row["quote"], script[uid]["text"]):
            raise ValueError(f"fact finding quote is not exact: {row['quote']!r}")
        if set(row["fact_ids"]) - ledger["facts"].keys():
            raise ValueError("fact finding cites an undefined fact")
        if (row["kind"] == "missing_citation" and set(row["fact_ids"]) <= set(script[uid]["fact_ids"])
                and set(row.get("claim_locations", ())) <= set(script[uid].get("claim_locations", ()))):
            raise ValueError("missing_citation finding names only references the utterance already cites")
    return {"status": "reject" if findings else "accept", "claims": claims,
            "findings": findings, "deterministic": []}


def check_prose_review(review, narration, ledger, duration, estimate):
    validate(PROSE_REVIEW, review)
    script = index(narration["script"])
    coverage = review["coverage"]
    names = [row["requirement"] for row in coverage]
    if set(names) != set(COVERAGE_NAMES) or len(names) != len(COVERAGE_NAMES):
        raise ValueError("prose review must cover every required dimension exactly once")
    findings = list(review["findings"])
    covered = {claim["location"].split("/", 1)[1] for claim in review["claims"]
               if claim["location"].startswith("script/")}
    if covered != script.keys():
        raise ValueError("prose review must cover every utterance")
    for row in coverage:
        if row["status"] == "covered" and not quote_in(row["quote"], " ".join(
                item["text"] for item in narration["script"])):
            raise ValueError(f"coverage quote is not exact: {row['quote']!r}")
        if (row["status"] == "partial" and row["quote"].strip()
                and not quote_in(row["quote"], " ".join(item["text"] for item in narration["script"]))):
            raise ValueError(f"coverage quote is not exact: {row['quote']!r}")
        if row["status"] in {"partial", "missing"}:
            related = [item for item in findings if item["location"].startswith("script/")
                       or item["location"] == "brief"]
            if not related:
                raise ValueError(f"coverage {row['requirement']} needs a finding")
    for claim in review["claims"]:
        if not claim["location"].startswith("script/"):
            raise ValueError("prose claim has an invalid location")
        uid = claim["location"].split("/", 1)[1]
        if uid not in script or not quote_in(claim["quote"], script[uid]["text"]):
            raise ValueError(f"prose claim quote is not exact: {claim['quote']!r}")
        if claim["verdict"] != "clear" and not any(item["location"] == claim["location"]
                                                   for item in findings):
            raise ValueError(f"prose claim {claim['location']} needs a finding")
    for row in findings:
        if set(row["fact_ids"]) - ledger["facts"].keys():
            raise ValueError("prose finding cites an undefined fact")
        if row["location"].startswith("script/"):
            uid = row["location"].split("/", 1)[1]
            if uid not in script or not quote_in(row["quote"], script[uid]["text"]):
                raise ValueError(f"prose finding quote is not exact: {row['quote']!r}")
        elif row["location"] == "brief":
            if not quote_in(row["quote"], brief_text(ledger)):
                raise ValueError("brief finding quote is not exact")
        else:
            raise ValueError(f"prose finding has an invalid location: {row['location']}")
    if not duration["min_seconds"] <= estimate <= duration["max_seconds"]:
        findings.append(finding("unclear", "script", narration["script"][0]["text"],
                                f"Estimated duration {estimate:.1f}s is outside "
                                f"{duration['min_seconds']}..{duration['max_seconds']}s.",
                                "Adjust the narration to the declared window.", owner="narration",
                                source="python"))
    return {"status": "reject" if findings else "accept", "coverage": coverage,
            "claims": review["claims"], "findings": findings, "deterministic": []}


def check_cue_review(review, cues, narration, ledger):
    validate(CUE_REVIEW, review)
    beats = index(cues["beats"])
    checked = {row["beat_id"] for row in review["checks"]}
    if checked != beats.keys() or len(review["checks"]) != len(beats):
        raise ValueError("cue review must check every beat exactly once")
    relationships = index(ledger["content"]["visible_relationships"])
    covered = {row["relationship_id"] for row in review["coverage"]}
    if covered != relationships.keys() or len(review["coverage"]) != len(relationships):
        raise ValueError("cue review must cover every relationship exactly once")
    findings = list(review["findings"])
    for row in review["checks"]:
        beat = beats[row["beat_id"]]
        if folded(row["cue_quote"]) != folded(beat["phrase"]):
            raise ValueError(f"cue quote differs from the beat phrase: {row['cue_quote']!r}")
        if not quote_in(row["description_quote"], beat["description"]):
            raise ValueError(f"cue description quote is not exact: {row['description_quote']!r}")
        if set(row["relationship_ids"]) - set(beat["relationship_ids"]):
            raise ValueError("cue check silently widens the beat's relationships")
        if row["verdict"] != "supported" and not any(item["location"] == f"beats/{row['beat_id']}"
                                                     for item in findings):
            raise ValueError(f"cue check {row['beat_id']} needs a finding")
    for row in review["coverage"]:
        if row["status"] == "covered" and not row["beat_ids"]:
            raise ValueError("covered relationship has no beat")
        if set(row["beat_ids"]) - beats.keys():
            raise ValueError("relationship coverage names an unknown beat")
        if any(row["relationship_id"] not in beats[bid]["relationship_ids"] for bid in row["beat_ids"]):
            raise ValueError("relationship coverage names a beat that does not carry the relationship")
        if row["status"] in {"partial", "missing"} and not any(
                item["location"] == f"relationships/{row['relationship_id']}" for item in findings):
            raise ValueError(f"relationship {row['relationship_id']} needs a finding")
    for row in findings:
        if set(row["fact_ids"]) - ledger["facts"].keys():
            raise ValueError("cue finding cites an undefined fact")
        if row["location"].startswith("beats/"):
            bid = row["location"].split("/", 1)[1]
            if bid not in beats or not (quote_in(row["quote"], beats[bid]["description"])
                                        or folded(row["quote"]) == folded(beats[bid]["phrase"])):
                raise ValueError(f"cue finding quote is not exact: {row['quote']!r}")
        elif row["location"].startswith("relationships/"):
            rid = row["location"].split("/", 1)[1]
            if rid not in relationships or not quote_in(row["quote"], relationships[rid]["description"]):
                raise ValueError("relationship finding quote is not exact")
        else:
            raise ValueError(f"cue finding has an invalid location: {row['location']}")
    return {"status": "reject" if findings else "accept", "checks": review["checks"],
            "coverage": review["coverage"], "findings": findings, "deterministic": []}


def review_call(call, out, name, skill, packet, schema, tokens, checker):
    try:
        output, used = call_validated(call, name, skill, packet, schema, tokens, out)
        return checker(output), used
    except ValueError as error:
        problem = str(error)
        save(out / f"{name}-contract-error.json",
             {"call": name, "error": problem, "packet_sha256": digest(packet)})
    corrected = {**packet, "contract_corrections": [{"problem": problem}]}
    output, used = call_validated(call, f"{name}-contract", skill, corrected, schema, tokens, out)
    try:
        return checker(output), used
    except ValueError as error:
        save(out / f"{name}-contract-error-final.json",
             {"call": used, "error": str(error), "packet_sha256": digest(corrected)})
        raise ReviewError(f"{name}: corrected response failed the contract check: {error}") from error


def verify_brief_gaps(call, out, ledger, findings, revision):
    steps = [{"id": row["id"], "explanation": row["explanation"]} for row in ledger["sections"]]
    if ledger["example"]:
        steps.extend({"id": f"example/{key}", "explanation": ledger["example"].get(key, "")}
                     for key in ("scenario", "assumptions", "result", "limits"))
    if ledger["transfer"]:
        steps.extend({"id": f"transfer/{key}", "explanation": ledger["transfer"].get(key, "")}
                     for key in ("question", "answer", "reasoning"))
    steps = [row for row in steps if row["explanation"].strip()]
    packet = {"question": ledger["request"]["question"], "objective": ledger["request"]["objective"],
              "steps": steps, "observations": [row["observation"] for row in findings]}
    section_choices = choices("", *[row["id"] for row in steps])
    schema = obj(decisions=seq(obj(index={"type": "integer", "minimum": 1, "maximum": len(findings)},
                                    status=choices("present", "absent", "uncertain"),
                                    section_id=section_choices, quote=TEXT), len(findings), len(findings)))
    decision, used = call_validated(call, f"verify-brief-gap-{revision:02d}",
                                    SKILLS / "verify-gap.md", packet, schema, 900, out)
    absent = []
    for row in decision["decisions"]:
        item = findings[row["index"] - 1]
        section = next((step for step in steps if step["id"] == row["section_id"]), None)
        if (row["status"] == "present" and section and quote_in(row["quote"], section["explanation"])):
            item["owner"] = "narration"
            item["verified_in_brief"] = {"section_id": section["id"], "quote": row["quote"]}
        elif row["status"] == "absent":
            absent.append(item)
        else:
            item["owner"] = "narration"
    save(out / f"verify-brief-gap-{revision:02d}.json", {"decision": decision, "findings": findings})
    if absent:
        raise Stop("reviewer_error", "story review confirmed a missing explanation in the brief",
                   findings=absent, diagnosis="intake-reviewer")


def route(findings, call, out, ledger, revision):
    brief_findings = [row for row in findings if row.get("owner") == "brief"]
    if brief_findings:
        verify_brief_gaps(call, out, ledger, brief_findings, revision)
    narration = [row for row in findings if row.get("owner") != "cues"]
    cues = [row for row in findings if row.get("owner") == "cues"]
    return narration, cues


def repair_settings(out):
    path = Path(os.environ.get(ENVIRONMENT_KEY, out / "repair-ledger.sqlite3")).resolve()
    return {"limit": repair_limit(), "ledger": str(path)}


def story_budget(directory, out, bundle_sha256):
    """A saved approval continues the same job; a standalone qualification starts its own."""
    approval = directory / "terminal.json"
    if not approval.exists():
        return repair_settings(out)
    receipt = read(approval)
    budget = repair_settings(directory)
    if (receipt.get("status") != "accepted" or receipt.get("bundle_sha256") != bundle_sha256
            or receipt.get("repair_budget") != budget
            or receipt.get("repaired") and not Path(budget["ledger"]).is_file()):
        raise ValueError("saved approval or shared repair budget changed")
    return budget


def topic_configuration(call, args, directory, out, topic, ledger):
    if not 0 <= args.repair_rounds <= MAX_REPAIRS:
        raise ValueError(f"repair rounds must be 0..{MAX_REPAIRS}")
    budget = story_budget(directory, out, ledger["bundle_sha256"])
    rate = args.speaking_rate
    duration = duration_budget(ledger["request"]["delivery"], rate,
                               args.min_seconds, args.max_seconds)
    signature = signature_config(args.signature, args.visual_signature)
    return {
        "schema_version": "StoryQualificationConfig/1",
        "topic": topic,
        "bundle_sha256": ledger["bundle_sha256"],
        "brief_sha256": ledger["brief_sha256"],
        "pack_sha256": ledger["pack_sha256"],
        "speaking_rate_wpm": rate,
        "duration": duration,
        "signature": signature,
        "repair_budget": budget,
        "repair_rounds": min(args.repair_rounds, budget["limit"]),
        "skills": skill_hashes(),
        "model": call.identity,
    }


def run_topic(call, args, directory, out, topic):
    out.mkdir(parents=True, exist_ok=True)
    ledger = build_ledger(read(directory / "bundle.json"), directory)
    configuration = topic_configuration(call, args, directory, out, topic, ledger)
    duration, rate, signature = (configuration[k] for k in ("duration", "speaking_rate_wpm", "signature"))
    rounds = configuration["repair_rounds"]
    config_path = out / "configuration.json"
    if config_path.exists() and read(config_path) != configuration:
        raise ValueError("story qualification configuration changed; use a new run directory")
    save(config_path, configuration)
    state = {"status": "withheld", "topic": topic, "bundle_sha256": ledger["bundle_sha256"],
             "brief_sha256": ledger["brief_sha256"],
             "configuration_sha256": digest(configuration), "attempts": [], "repair_tickets": [],
             "render_submitted": False, "delivery_authorized": False,
             "model": call.identity}
    narration = cues = None
    estimate = words = None
    try:
        if ledger["findings"]:
            raise Stop("reviewer_error", "the accepted brief has a deterministic ledger defect",
                       findings=ledger["findings"], diagnosis="intake-reviewer")
        intake(call, out, ledger, state)
        state["intake_sha256"] = digest(state["intake"])
        pending_narration, pending_cues = [], []
        last = None
        for attempt in range(1, rounds + 2):
            if attempt > 1:
                ticket = claim(Path(configuration["repair_budget"]["ledger"]), str(out.resolve()),
                               "story_revision", attempt)
                if ticket is None:
                    raise Stop("repair_budget_exhausted", "No shared content repairs remain.",
                               findings=last, diagnosis=_diagnose(last))
                state["repair_tickets"].append({"attempt": attempt, "ticket": ticket})
            if narration is None or pending_narration:
                narration, narration_call = author_narration(
                    call, out, ledger, state, duration, attempt, pending_narration, narration)
                cues = None
            narration_findings, metrics = check_narration(narration, ledger, duration)
            if narration_findings:
                last = narration_findings
                save(out / f"narration-checks-{attempt:02d}.json",
                     {"findings": narration_findings, "metrics": metrics})
                state["attempts"].append({"attempt": attempt, "status": "repair",
                                          "findings": narration_findings})
                if attempt <= rounds:
                    pending_narration, pending_cues = narration_findings, []
                    continue
                raise Stop("withheld", "narration failed deterministic checks after the repair budget",
                           findings=narration_findings, diagnosis="narration")
            if cues is None or pending_cues:
                cues, cues_call = author_cues(
                    call, out, ledger, narration, duration, attempt, pending_cues, cues)
            cue_findings, cue_metrics = check_cues(cues, narration, ledger, duration)
            if cue_findings:
                last = cue_findings
                save(out / f"cue-checks-{attempt:02d}.json",
                     {"findings": cue_findings, "metrics": cue_metrics})
                state["attempts"].append({"attempt": attempt, "status": "repair",
                                          "findings": cue_findings})
                if attempt <= rounds:
                    pending_narration, pending_cues = [], cue_findings
                    continue
                raise Stop("withheld", "cues failed deterministic checks after the repair budget",
                           findings=cue_findings, diagnosis="cues")
            estimate, words = estimate_duration(narration["script"], rate)
            narration_review_tokens = max(3200, 2600 + 2 * words)
            fact_review, fact_call = review_call(
                call, out, f"review-facts-{attempt:02d}", SKILLS / "review-facts.md",
                fact_review_packet(ledger, narration), fact_review_schema(ledger), narration_review_tokens,
                lambda value: check_fact_review(value, narration, ledger))
            prose_review, prose_call = review_call(
                call, out, f"review-prose-{attempt:02d}", SKILLS / "review-prose.md",
                prose_review_packet(ledger, narration, state, duration, estimate, words),
                PROSE_REVIEW, narration_review_tokens,
                lambda value: check_prose_review(value, narration, ledger, duration, estimate))
            cue_review, cue_review_call = review_call(
                call, out, f"review-cues-{attempt:02d}", SKILLS / "review-cues.md",
                cue_review_packet(ledger, narration, cues, duration), CUE_REVIEW,
                max(2600, 200 * len(cues["beats"])),
                lambda value: check_cue_review(value, cues=cues, narration=narration, ledger=ledger))
            combined = [
                *[dict(row, owner="narration", source="facts") for row in fact_review["findings"]],
                *[dict(row, owner=("brief" if row["location"] == "brief" else "narration"),
                       source="prose") for row in prose_review["findings"]],
                *[dict(row, owner=("brief" if row["location"] == "brief" else "cues"),
                       source="cues") for row in cue_review["findings"]],
            ]
            decision = {
                "attempt": attempt,
                "narration_call": narration_call,
                "cues_call": cues_call,
                "fact_review_call": fact_call,
                "prose_review_call": prose_call,
                "cue_review_call": cue_review_call,
                "narration_sha256": digest(narration),
                "cues_sha256": digest(cues),
                "fact_review_sha256": digest(fact_review),
                "prose_review_sha256": digest(prose_review),
                "cue_review_sha256": digest(cue_review),
                "duration": {**duration, "estimated_seconds": estimate, "words": words},
                "cue_coverage": cue_metrics,
                "findings": combined,
                "status": "accepted" if not combined and all(
                    item["status"] == "accept" for item in (fact_review, prose_review, cue_review))
                    else "repair",
            }
            save(out / f"attempt-{attempt:02d}.json", decision)
            if decision["status"] == "accepted":
                state["attempts"].append({"attempt": attempt, "status": "accepted", "findings": []})
                final = {
                    "schema_version": "StoryCues/2" if "claim_support" in ledger else "StoryCues/1",
                    "topic": topic,
                    "bundle_sha256": ledger["bundle_sha256"],
                    "brief_sha256": ledger["brief_sha256"],
                    "title": narration["title"],
                    "voice_direction": narration["voice_direction"],
                    "script": narration["script"],
                    "beats": cues["beats"],
                    "signature": signature,
                    "duration": {**duration, "estimated_seconds": estimate, "words": words},
                    "ledger": story_ledger(ledger),
                    "intake": state["intake"],
                    "reviews": {"facts": digest(fact_review), "prose": digest(prose_review),
                                "cues": digest(cue_review)},
                    "configuration_sha256": digest(configuration),
                }
                final["story_sha256"] = digest(final)
                save(out / "final.json", final)
                state.update(status="accepted", final_sha256=final["story_sha256"],
                             duration=final["duration"], findings=[])
                break
            last = combined
            state["attempts"].append({"attempt": attempt, "status": "repair", "findings": combined})
            if attempt <= rounds:
                pending_narration, pending_cues = route(combined, call, out, ledger, attempt)
                continue
            raise Stop("withheld", "story reviews still have findings after the repair budget",
                       findings=combined, diagnosis=_diagnose(combined))
        else:
            raise Stop("withheld", "story qualification ended without a verdict",
                       findings=last or [], diagnosis=_diagnose(last or []))
    except Stop as error:
        state.update(status=error.status, reason=error.reason, findings=error.findings,
                     diagnosis=error.diagnosis)
    except ReviewError as error:
        state.update(status="reviewer_error", reason=str(error), diagnosis="reviewer")
    except (ValueError, KeyError, RuntimeError, OSError) as error:
        state.update(status="infrastructure_error", reason=str(error), diagnosis="pipeline")
    if narration is not None and cues is not None:
        save(out / "draft.json", {"status": state["status"], "title": narration["title"],
                                  "voice_direction": narration["voice_direction"],
                                  "script": narration["script"], "beats": cues["beats"],
                                  "signature": signature,
                                  "duration": None if estimate is None else
                                  {**duration, "estimated_seconds": estimate, "words": words}})
    save(out / "terminal-outcome.json", state)
    return state


def _diagnose(findings):
    owners = {row.get("owner", "narration") for row in findings}
    if "brief" in owners:
        return "intake"
    if owners == {"cues"}:
        return "cues"
    if owners == {"narration"}:
        return "narration"
    return "narration+cues"


def audit_checks(story, ledger, duration, *, final=False, expected_sha256=None):
    """Objective checks the independent audit can run without the model."""
    findings = []
    version = "StoryCues/2" if "claim_support" in ledger else "StoryCues/1"
    if (final or "schema_version" in story or "ledger" in story) and (
            story.get("schema_version") != version or story.get("brief_sha256") != ledger["brief_sha256"]
            or story.get("bundle_sha256") != ledger["bundle_sha256"]
            or story.get("ledger") != story_ledger(ledger)):
        findings.append(finding("missing_citation", "ledger", "", "Story references differ from the reviewed brief.",
                                "Reconstruct the ledger from the bound brief.", owner="brief", source="audit"))
    if final and (not expected_sha256 or story.get("story_sha256") != expected_sha256
                  or digest({k: v for k, v in story.items() if k != "story_sha256"}) != expected_sha256):
        findings.append(finding("fidelity", "story", "", "The final differs from its acceptance receipt.",
                                "Recover the exact reviewed story.", owner="narration", source="audit"))
    narration = {key: story[key] for key in ("title", "voice_direction", "script") if key in story}
    cues = {"beats": story.get("beats", [])}
    try:
        narration_findings, narration_metrics = check_narration(narration, ledger, duration)
        findings.extend(narration_findings)
    except (ValueError, KeyError) as error:
        narration_metrics = {}
        findings.append(finding("capability", "script", (story.get("script") or [{}])[0].get("text", ""),
                                f"The story script is not a valid narration: {error}",
                                "Repair the story artifact before delivery.", owner="narration",
                                source="audit"))
    try:
        cue_findings, cue_metrics = check_cues(cues, story, ledger, duration)
        findings.extend(cue_findings)
    except (ValueError, KeyError) as error:
        cue_metrics = {}
        findings.append(finding("capability", "beats", "",
                                f"The beat plan is not a valid cue sequence: {error}",
                                "Repair the story artifact before delivery.", owner="cues",
                                source="audit"))
    return findings, {"narration": narration_metrics, "cues": cue_metrics}


def clone_call(call, out):
    item = Calls(out, call.runtime, call.weights, call.lease)
    item.identity, item.endpoint = call.identity, call.endpoint
    return item


def qualify_command(args):
    repair_limit()
    os.environ.setdefault("BRIEFGEN_TANDEM_CONTEXT", "12288")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    directory = args.bundle if args.bundle.is_dir() else args.bundle.parent
    with Calls.for_tandem(out, args.tandem_root, args.lease).tandem(args.tandem_root) as call:
        topic_call = clone_call(call, out)
        try:
            state = run_topic(topic_call, args, directory, out, args.topic or directory.name)
        except Stop as error:
            state = {"status": error.status, "reason": error.reason, "findings": error.findings,
                     "diagnosis": error.diagnosis}
        except Exception as error:
            state = {"status": "infrastructure_error", "reason": str(error), "diagnosis": "pipeline",
                     "render_submitted": False, "delivery_authorized": False}
            save(out / "terminal-outcome.json", state)
    print(json.dumps(state, ensure_ascii=False))


def benchmark_command(args):
    repair_limit()
    os.environ.setdefault("BRIEFGEN_TANDEM_CONTEXT", "12288")
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    cases = read(args.cases)
    if "accepted" in cases and "flawed" in cases:
        from briefgen.educational_quality import check_manifest
        check_manifest(cases)
    cases = cases.get("accepted", cases)
    only = {item for item in args.only.split(",") if item}
    with Calls.for_tandem(out, args.tandem_root, args.lease).tandem(args.tandem_root) as call:
        save(out / "run-configuration.json", {
            "schema_version": "StoryBenchmark/1", "model": call.identity,
            "cases_sha256": digest(cases), "speaking_rate_wpm": args.speaking_rate,
            "min_seconds": args.min_seconds, "max_seconds": args.max_seconds,
            "signature": args.signature, "repair_rounds": args.repair_rounds,
            "skills": skill_hashes(),
        })
        summary = {}
        for topic, relative in sorted(cases.items()):
            if only and topic not in only:
                continue
            topic_out = out / topic
            terminal = topic_out / "terminal-outcome.json"
            if terminal.exists():
                state = read(terminal)
                directory = args.root / relative
                ledger = build_ledger(read(directory / "bundle.json"), directory)
                expected = topic_configuration(call, args, directory, topic_out, topic, ledger)
                if (state.get("configuration_sha256") != digest(expected)
                        or read(topic_out / "configuration.json") != expected
                        or state.get("bundle_sha256") != ledger["bundle_sha256"]):
                    raise ValueError(f"{topic}: cannot resume with a different bundle or story configuration")
                if state.get("status") == "accepted":
                    story = read(topic_out / "final.json")
                    findings, _ = audit_checks(story, ledger, expected["duration"], final=True,
                                               expected_sha256=state["final_sha256"])
                    if findings:
                        raise ValueError(f"{topic}: accepted story no longer matches its review")
            else:
                topic_call = clone_call(call, topic_out)
                try:
                    state = run_topic(topic_call, args, args.root / relative, topic_out, topic)
                except Exception as error:
                    topic_out.mkdir(parents=True, exist_ok=True)
                    state = {"status": "infrastructure_error", "topic": topic,
                             "reason": str(error), "diagnosis": "pipeline"}
                    save(terminal, state)
            summary[topic] = {"status": state.get("status"), "diagnosis": state.get("diagnosis"),
                              "final_sha256": state.get("final_sha256"),
                              "findings": len(state.get("findings", [])),
                              "rounds": len(state.get("attempts", [])), "path": relative}
            save(out / "summary.json", summary)
            print(json.dumps({"topic": topic, **summary[topic]}, ensure_ascii=False), flush=True)
    write_benchmark_report(out, summary)


def write_benchmark_report(out, summary):
    accepted = sum(1 for row in summary.values() if row.get("status") == "accepted")
    lines = ["# Story qualification benchmark", "",
             f"Accepted: {accepted}/{len(summary)}", "",
             "| Topic | Status | Diagnosis | Rounds | Findings | Final |",
             "| --- | --- | --- | --- | --- | --- |"]
    for topic, row in sorted(summary.items()):
        lines.append(f"| {topic} | {row.get('status') or ''} | {row.get('diagnosis') or ''} | "
                     f"{row.get('rounds', 0)} | {row.get('findings', 0)} | "
                     f"`{row.get('final_sha256') or ''}` |")
    (out / "benchmark-report.md").write_text("\n".join(lines) + "\n")


def check_audit(audit, story, ledger):
    validate(AUDIT, audit)
    if (audit["verdict"] == "accept") != (not audit["findings"]):
        raise ValueError("audit verdict contradicts its findings")
    corpus = " ".join(
        [story.get("title", ""), story.get("voice_direction", "")]
        + [row["text"] for row in story["script"]]
        + [row["phrase"] for row in story["beats"]]
        + [row["description"] for row in story["beats"]]
        + [brief_text(ledger)])
    for row in audit["findings"]:
        if not quote_in(row["quote"], corpus):
            raise ValueError(f"audit finding quote is not exact: {row['quote']!r}")
    return audit


def audit_command(args):
    os.environ.setdefault("BRIEFGEN_TANDEM_CONTEXT", "12288")
    args.out.mkdir(parents=True, exist_ok=True)
    summary = read(args.run / "summary.json") if (args.run / "summary.json").exists() else {}
    configuration = read(args.run / "run-configuration.json")
    results = {}
    with Calls.for_tandem(args.out, args.tandem_root, args.lease).tandem(args.tandem_root) as call:
        for topic in sorted(summary):
            topic_out = args.run / topic
            final = topic_out / "final.json"
            draft = topic_out / "draft.json"
            terminal = read(topic_out / "terminal-outcome.json") if (topic_out / "terminal-outcome.json").exists() else {}
            story_path = final if final.exists() else draft if draft.exists() else None
            if story_path is None:
                results[topic] = {"audit": "not_run", "pipeline": terminal.get("status"),
                                  "reason": "no story artifact"}
                continue
            story = read(story_path)
            bundle = read(args.root / summary[topic].get("path", "") / "bundle.json") if summary[topic].get("path") else None
            if bundle is None:
                results[topic] = {"audit": "not_run", "pipeline": terminal.get("status"),
                                  "reason": "bundle path unavailable"}
                continue
            directory = args.root / summary[topic]["path"]
            ledger = build_ledger(bundle, directory)
            duration = duration_budget(bundle["request"]["delivery"], configuration["speaking_rate_wpm"],
                                       configuration["min_seconds"], configuration["max_seconds"])
            deterministic, metrics = audit_checks(story, ledger, duration, final=story_path == final,
                                                  expected_sha256=terminal.get("final_sha256"))
            packet = {
                "request": bundle["request"], "brief": bundle["brief"]["content"],
                **statement_context(ledger),
                "story": {"title": story["title"], "script": story["script"],
                          "beats": story["beats"], "duration": {**duration, **metrics["narration"]}},
            }
            try:
                audit_topic_out = args.out / topic
                audit_topic_out.mkdir(parents=True, exist_ok=True)
                audit, used = review_call(
                    call, audit_topic_out, f"audit-story-{topic}", SKILLS / "audit.md",
                    packet, AUDIT, 3000, lambda value: check_audit(value, story, ledger))
                pipeline = terminal.get("status")
                verdict = "reject" if deterministic else audit["verdict"]
                results[topic] = {"audit": verdict, "model_verdict": audit["verdict"],
                                  "pipeline": pipeline,
                                  "artifact": "final" if final.exists() else "draft",
                                  "findings": audit["findings"], "deterministic": deterministic,
                                  "metrics": metrics, "call": used,
                                  "override": "deterministic" if deterministic and audit["verdict"] == "accept" else None,
                                  "agree": (None if pipeline not in {"accepted", "withheld"}
                                            else (verdict == "accept") == (pipeline == "accepted"))}
                save(audit_topic_out / f"audit-{topic}.json", results[topic])
            except Exception as error:
                results[topic] = {"audit": "reviewer_error", "pipeline": terminal.get("status"),
                                  "reason": str(error)}
            save(args.out / "audit.json", results)
    write_audit_report(args.out, results)


def write_audit_report(out, results):
    agree = sum(1 for row in results.values() if row.get("agree"))
    lines = ["# Independent story audit", "", f"Agreements: {agree}/{len(results)}", "",
             "| Topic | Pipeline | Audit | Model | Deterministic | Agree |",
             "| --- | --- | --- | --- | --- | --- |"]
    for topic, row in sorted(results.items()):
        lines.append(f"| {topic} | {row.get('pipeline') or ''} | {row.get('audit')} | "
                     f"{row.get('model_verdict') or ''} | {len(row.get('deterministic', []))} | "
                     f"{row.get('agree', '')} |")
    (out / "audit-report.md").write_text("\n".join(lines) + "\n")


def parser():
    result = ArgumentParser(description=__doc__)
    sub = result.add_subparsers(dest="command", required=True)

    def common(item):
        item.add_argument("--tandem-root", type=Path,
                          default=HOME / "ai/autonomous-daily/researched-video/quality-30")
        item.add_argument("--lease", type=Path, default=HOME / "ai/storyboard-build/v2/gpu.lock")
        item.add_argument("--speaking-rate", type=int, default=150)
        item.add_argument("--min-seconds", type=int)
        item.add_argument("--max-seconds", type=int)
        item.add_argument("--signature", default="paper")
        item.add_argument("--visual-signature")
        item.add_argument("--repair-rounds", type=int, default=MAX_REPAIRS)

    qualify = sub.add_parser("qualify")
    qualify.add_argument("bundle", type=Path)
    qualify.add_argument("--out", type=Path, required=True)
    qualify.add_argument("--topic")
    common(qualify)
    qualify.set_defaults(function=qualify_command)

    benchmark = sub.add_parser("benchmark")
    benchmark.add_argument("--cases", type=Path, required=True)
    benchmark.add_argument("--root", type=Path, required=True)
    benchmark.add_argument("--out", type=Path, required=True)
    benchmark.add_argument("--only", default="")
    common(benchmark)
    benchmark.set_defaults(function=benchmark_command,
                           min_seconds=BENCHMARK_WINDOW[0], max_seconds=BENCHMARK_WINDOW[1])

    audit = sub.add_parser("audit")
    audit.add_argument("--run", type=Path, required=True)
    audit.add_argument("--root", type=Path, required=True)
    audit.add_argument("--out", type=Path, required=True)
    common(audit)
    audit.set_defaults(function=audit_command)
    return result


def main():
    args = parser().parse_args()
    if args.command == "benchmark" and (args.min_seconds, args.max_seconds) != BENCHMARK_WINDOW:
        raise SystemExit("the frozen benchmark requires a 35–75-second window")
    if getattr(args, "repair_rounds", 0) < 0 or getattr(args, "repair_rounds", 0) > MAX_REPAIRS:
        raise SystemExit(f"repair rounds must be 0..{MAX_REPAIRS}")
    args.function(args)


if __name__ == "__main__":
    main()
