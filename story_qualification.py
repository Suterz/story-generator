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
    equation_text,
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
from briefgen.repair_budget import LIMIT, claim, repair_limit, ticket_history, verify_budget
from researched_story import observed_arithmetic, packet_trial, story_budget, validate_cue_sequence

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
PACKET_NARRATION = obj(title=TEXT, voice_direction=TEXT,
                       script=seq(obj(id=ID, text=TEXT, pause_after_ms=PAUSE), 3, 13))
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
    """Original token boundaries for the v1/v2 citation readers."""
    pattern = r"(?<![\w.])[-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?![\w]|\.[0-9])"
    return {token.replace(",", "").replace("−", "-") for token in re.findall(pattern, text)}


LESSON_NUMBER = re.compile(r"(?<![\w.])[-−]?(?:(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?|\.\d+)"
                           r"(?:[eE][+−-]?\d+|[⁻⁺]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?(?!\d|\.\d)")


def lesson_numerals(text):
    """Read quantities next to units, retaining signs, decimals and exponents."""
    return {re.sub(r"^(-?)\.", r"\g<1>0.", token.replace(",", "").replace("−", "-"))
            for token in LESSON_NUMBER.findall(text)}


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


def skill_path(name, ledger=None):
    intake = name in ("check-teaching.md", "check-answer.md")
    if ledger and "evidence_policy" in ledger and (intake or name in (
            "narration.md", "review-facts.md", "verify-gap.md")):
        return SKILLS / "packet" / name
    if intake:
        return WRITER_SKILLS / "v9" / name
    return SKILLS / name


def skill_hashes(ledger=None):
    names = ("narration.md", "cues.md", "review-facts.md", "review-prose.md",
             "review-cues.md", "verify-gap.md", "audit.md")
    if ledger and "evidence_policy" in ledger:
        names += ("check-teaching.md", "check-answer.md")
    return {name: safe_sha(skill_path(name, ledger)) for name in names}


def build_ledger(bundle, directory):
    from briefgen.educational_quality import check_bundle

    bundle_sha256 = digest(bundle)
    statements = {}
    if packet_trial(bundle):
        from briefgen.review_bundle import read_packet_trial

        # Keep source labels, locations and content in one snapshot even if
        # the caller reuses its input object for another draft.
        document = deepcopy(bundle)
        bundle, statements["packet_budget"] = read_packet_trial(document, directory)
        statements["evidence_policy"] = document["schema_version"]
        statements["prior_tickets"] = read(directory / "outcome.json")["repair_history"]
    check_bundle(bundle)
    request, pack, brief = (bundle[name] for name in ("request", "evidence", "brief"))
    if "evidence_policy" in statements:
        # The trial reader has already checked the full bundle and snapshots.
        statements["source_records"] = pack["sources"]
        statements["passage_locations"] = {p["id"]: {k: p[k] for k in ("source_id", "start", "end")}
                                             for p in pack["passages"]}
        if "claim_citations" in bundle:
            statements["statement_citations"] = {loc: row["sources"]
                                                   for loc, row in bundle["claim_citations"]["records"].items()}
    elif bundle.get("schema_version") == "BriefBundle/2":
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
    material = [row for row in pack["material"] if row["status"] in {"approved", "hypothetical"}]
    calculations = index(content["derivations"])
    origins = {**{key: row["quote"] for key, row in passages.items()},
               **{row["id"]: row["text"] for row in material},
               **{key: equation_text(row["expression"], row["result"]) for key, row in calculations.items()}}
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
        **({} if "evidence_policy" in statements else {"citations": citations}),
        **statements,
        "evidence": {key: row["quote"] for key, row in passages.items()},
        "sources": {key: row["publisher"] for key, row in sources.items()},
        "passage_sources": {key: sources[row["source_id"]]["publisher"] for key, row in passages.items()},
        "origins": origins,
        "material": material,
        "requirements": requirements,
        "bundle_sha256": bundle_sha256,
        "brief_sha256": digest(brief),
        "pack_sha256": digest(pack),
        "findings": findings,
    }


def allowed_numbers(ledger, fact_ids, locations=()):
    if "evidence_policy" in ledger:
        # Keep the vocabulary of the reviewed lesson. Source-only numerals,
        # unverified caller notes and metadata cannot extend it.
        return lesson_numerals(brief_text(ledger))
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


def learning_task(ledger):
    """The learner's goal. Source material cannot fill a gap in the explanation."""
    fields = ("question", "audience", "prior", "objective", "scope", "takeaway")
    return {k: ledger["request"][k] for k in fields}


def intake(call, out, ledger, state):
    content = ledger["content"]
    if "evidence_policy" in ledger:
        task = learning_task(ledger)
        brief = content
    else:
        task = {"question": ledger["request"]["question"]}
        brief = {
            "premises": [row["proposition"] for row in content["facts"]],
            "introduction": content["introduction"]["explanation"],
            "explanation": [row["explanation"] for row in content["steps"]],
            "conclusion": content["conclusion"]["explanation"],
            "example": content["example"],
            "transfer": content["transfer"],
        }
    answer, answer_call = call_validated(
        call, "intake-answer", skill_path("check-teaching.md", ledger),
        {**task, "brief": brief}, TEACHING, 800, out)
    complete, complete_call = call_validated(
        call, "intake-complete", skill_path("check-answer.md", ledger),
        {**task, "answer": answer["answer"]}, COMPLETE, 320, out)
    bound = ("facts", "sections", "terms", "example", "transfer", "relationships", "citations", "brief_sha256")
    if "claim_support" in ledger:
        bound += ("claim_support",)
    projection = story_ledger(ledger) if "evidence_policy" in ledger else {key: ledger[key] for key in bound}
    state["intake"] = {"answer": answer["answer"], "gap": answer["gap"],
                       "completeness": complete, "calls": [answer_call, complete_call],
                       "ledger_sha256": digest(projection)}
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


def narration_schema(ledger, *, generating=False):
    if "evidence_policy" in ledger:
        return deepcopy(PACKET_NARRATION)
    return bound_narration_schema(ledger["facts"].keys() if generating else (), ledger.get("claim_support"))


def review_schema(ledger, template):
    schema = deepcopy(template)
    fields = ("claims", "findings") if template is FACT_REVIEW else ("findings",)
    for field in fields:
        item = schema["properties"][field]["items"]
        if "evidence_policy" in ledger:
            del item["properties"]["fact_ids"]
            item["required"].remove("fact_ids")
            if field == "findings":
                kinds = item["properties"]["kind"]["enum"]
                item["properties"]["kind"] = choices(*(k for k in kinds if k != "missing_citation"))
        elif template is FACT_REVIEW:
            bind_locations(item, ledger.get("claim_support"))
    return schema


def fact_review_schema(ledger):
    return review_schema(ledger, FACT_REVIEW)


def story_context(ledger):
    """Keep caller status in the request and supply each complete excerpt once."""
    context = {"request": ledger["request"], "brief": ledger["content"],
               **({"claim_support": ledger["claim_support"]} if "claim_support" in ledger else {}),
               "evidence_index": {key: {"publisher": ledger["passage_sources"][key], "quote": quote}
                                  for key, quote in ledger["evidence"].items()}}
    if "evidence_policy" in ledger:
        from briefgen.contracts import web_sources

        context.update(evidence_policy=ledger["evidence_policy"],
                       evidence_rule="Check the lesson against all retained quotations. Draft references are hints. "
                                     "Only approved caller records supply actual givens. Keep hypotheticals conditional. "
                                     "Ignore leads and uncertain items as evidence.")
        for key, location in ledger["passage_locations"].items():
            context["evidence_index"][key].update(location)
        if records := web_sources(ledger["source_records"], ledger["passage_locations"].values()):
            context["web_sources"] = records
        if "statement_citations" in ledger:
            context["statement_citations"] = ledger["statement_citations"]
    return context


def story_ledger(ledger):
    """The same projection is reconstructed from the original bundle during the independent audit."""
    if "evidence_policy" in ledger:
        keys = ("evidence_policy", "bundle_sha256", "brief_sha256", "pack_sha256", "content",
                "evidence", "source_records", "passage_locations", "material")
        if "statement_citations" in ledger:
            keys += ("statement_citations",)
        return {k: ledger[k] for k in keys}
    content = ledger["content"]
    saved = {key: ledger[key] for key in ("brief_sha256", "bundle_sha256", "citations", "evidence",
                                           "terms", "example", "transfer", "derivations", "calculations")}
    saved.update(facts=[{k: row[k] for k in ("id", "proposition", "scope", "evidence_ids")}
                        for row in content["facts"]],
                 sections=[{"id": row["id"], "fact_ids": row["fact_ids"]} for row in ledger["sections"]],
                 visible_relationships=content["visible_relationships"])
    if "claim_support" in ledger:
        saved["claim_support"] = ledger["claim_support"]
    if "claim_support" in ledger or ledger["material"]:
        saved["material"] = ledger["material"]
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


def repair_requests(ledger, repairs):
    if "evidence_policy" not in ledger:
        return repairs
    # Generic Python findings have a legacy fact_ids field, even when empty.
    return [{k: v for k, v in row.items() if k != "fact_ids"} for row in repairs]


def narration_packet(ledger, state, duration, repairs):
    return {
        **story_context(ledger),
        "intake": {"answer": state["intake"]["answer"]},
        "duration": duration,
        "required_repairs": repair_requests(ledger, repairs),
    }


def numeral_findings(ledger, text, location, owner, refs=(), locations=()):
    packet = "evidence_policy" in ledger
    used = lesson_numerals(text) if packet else numeric_tokens(text)
    extra = used - allowed_numbers(ledger, refs, locations)
    if not extra:
        return []
    return [finding("numeric", location, text, "Unsupported numeral(s): " + ", ".join(sorted(extra)) + ".",
                    ("Use only numerals from the reviewed lesson." if packet else
                     "Use only numerals supported by the utterance's citations."),
                    refs, owner=owner, source="python")]


def check_narration(narration, ledger, duration):
    validate(narration_schema(ledger), narration)
    script = {row["id"]: row for row in narration["script"]}
    if len(script) != len(narration["script"]):
        raise ValueError("duplicate utterance ID")
    findings = []
    if "evidence_policy" in ledger:
        if "title" in script:
            raise ValueError("title is reserved for the display title")
        findings.extend(numeral_findings(ledger, narration["title"], "title", "narration"))
    cited = set()
    for row in narration["script"]:
        refs = row.get("fact_ids", [])
        if set(refs) - ledger["facts"].keys():
            findings.append(finding("missing_evidence", f"script/{row['id']}", row["text"],
                                    "The utterance cites an undefined fact.",
                                    "Cite only facts from the approved brief.", owner="narration",
                                    source="python"))
            continue
        cited |= set(refs)
        findings.extend(numeral_findings(ledger, row["text"], f"script/{row['id']}", "narration",
                                         refs, row.get("claim_locations", ())))
        for row_check in stated_percentages(row["text"]):
            if not row_check["valid"]:
                findings.append(finding("numeric", f"script/{row['id']}", row["text"],
                                        "The stated percentage does not match its operands.",
                                        "Recompute the percentage exactly.", refs,
                                        owner="narration", source="python"))
        for row_check in observed_arithmetic(row["text"]):
            if not row_check["correct"]:
                findings.append(finding("numeric", f"script/{row['id']}", row["text"],
                                        f"The stated result for {row_check['shown']} is wrong.",
                                        "Recompute the arithmetic exactly.", refs,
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
    metrics = {"estimated_seconds": estimate, "words": words}
    if "evidence_policy" not in ledger:
        metrics["cited_facts"] = sorted(cited)
    return findings, metrics


def author_narration(call, out, ledger, state, duration, revision, repairs, previous=None):
    packet = narration_packet(ledger, state, duration, repairs)
    if repairs:
        packet["previous_narration"] = previous
    narration, used = call_validated(
        call, f"author-narration-{revision:02d}", skill_path("narration.md", ledger), packet,
        narration_schema(ledger, generating=True), 4200, out)
    save(out / f"narration-{revision:02d}.json", narration)
    return narration, used


def author_cues(call, out, ledger, narration, duration, revision, repairs, previous=None):
    estimate, words = estimate_duration(narration["script"], duration["speaking_rate_wpm"])
    packet = {
        **story_context(ledger),
        "script": narration["script"],
        "duration": {**duration, "estimated_seconds": estimate, "words": words},
        "beat_limit": cue_limit(duration),
        "required_repairs": repair_requests(ledger, repairs),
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
        if "evidence_policy" in ledger:
            findings.extend(numeral_findings(ledger, beat["description"], f"beats/{beat['id']}", "cues"))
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
    packet = story_context(ledger)
    packet["evidence_index"].update({key: {"publisher": "derivation", "quote": ledger["origins"][key]}
                                     for key in ledger["calculations"]})
    if "evidence_policy" in ledger:
        packet["title"] = narration["title"]
    packet["script"] = cited_script(narration, ledger)
    return packet


def cited_script(narration, ledger):
    fields = ("id", "text") if "evidence_policy" in ledger else ("id", "text", "fact_ids")
    if "claim_support" in ledger:
        fields += ("claim_locations",)
    return [{key: row[key] for key in fields} for row in narration["script"]]


def prose_review_packet(ledger, narration, state, duration, estimate, words):
    return {
        **story_context(ledger),
        "intake": {"answer": state["intake"]["answer"]},
        "script": narration["script"],
        "duration": {**duration, "estimated_seconds": estimate, "words": words},
    }


def cue_review_packet(ledger, narration, cues, duration):
    packet = {
        **story_context(ledger),
        "script": cited_script(narration, ledger),
        "beats": cues["beats"],
        "duration": duration,
    }
    if "evidence_policy" in ledger:
        packet["evidence_rule"] += (" For each beat, use an exact, unique description_quote that includes "
                                    "all displayed numerals and units. Preserve case.")
    return packet


def teaching_fields(ledger, *, verbatim=False):
    content = ledger["content"]
    parts = [row["proposition"] for row in ledger["facts"].values()]
    if "evidence_policy" in ledger:
        parts.extend(row["scope"] for row in ledger["facts"].values())
        parts.extend(row["term"] for row in content["terms"])
    parts.extend([content["introduction"]["explanation"],
                  *[row["explanation"] for row in content["steps"]],
                  content["conclusion"]["explanation"]])
    parts.extend(row["definition"] for row in content["terms"])
    parts.extend(row["description"] for row in content.get("visible_relationships", []))
    if verbatim:
        parts.extend(row[k] for row in ledger["derivations"] for k in ("expression", "result"))
    else:
        parts.extend(ledger["origins"][row["id"]] for row in ledger["derivations"])
    if content["example"]:
        parts.extend(content["example"][key] for key in ("scenario", "assumptions", "result", "limits"))
    if content["transfer"]:
        parts.extend(content["transfer"][key] for key in ("question", "answer", "reasoning"))
    return parts


def brief_text(ledger):
    return "\n".join(teaching_fields(ledger))


def packet_quote(quote, text):
    """Find the exact words, with no partial numbers, changed unit symbols or ambiguous occurrences."""
    from briefgen.evidence_refs import resolve_quote

    span = resolve_quote(text, quote)
    return span if span and text[slice(*span)] == quote.strip() else None


def teaching_quote(quote, ledger):
    if "evidence_policy" in ledger:
        return any(packet_quote(quote, field) for field in teaching_fields(ledger, verbatim=True))
    return quote_in(quote, brief_text(ledger))


def check_number_coverage(location, text, spans):
    """An exact quote elsewhere on the line cannot clear an unexamined quantity."""
    for number in LESSON_NUMBER.finditer(text):
        if not any(start <= number.start() and number.end() <= end for start, end in spans):
            raise ValueError(f"{location}: include {number[0]!r} and its role in a review quote")


def check_fact_review(review, narration, ledger):
    validate(fact_review_schema(ledger), review)
    packet = "evidence_policy" in ledger
    script = index(narration["script"])
    if packet:
        if "title" in script:
            raise ValueError("title is reserved for the display title")
        script["title"] = {"text": narration["title"]}

    def location(uid):
        return "title" if packet and uid == "title" else f"script/{uid}"

    locations = {location(uid): uid for uid in script}
    claims = review["claims"]
    covered = {row["utterance_id"] for row in claims}
    if covered != script.keys():
        raise ValueError("fact review must cover every utterance" + (" and the title" if packet else ""))
    findings = list(review["findings"])
    unseen = {uid: set(row.get("claim_locations", ())) for uid, row in script.items()}
    spans = {uid: [] for uid in script}
    for claim in claims:
        uid = claim["utterance_id"]
        line = script[uid]["text"]
        if packet:
            span = packet_quote(claim["quote"], line)
            if not span:
                raise ValueError(f"{uid}: quote unique, complete words exactly: {claim['quote']!r}")
            spans[uid].append(span)
        elif not quote_in(claim["quote"], line):
            raise ValueError(f"fact claim quote is not exact: {claim['quote']!r}")
        if not packet and set(claim["fact_ids"]) - set(script[uid]["fact_ids"]):
            raise ValueError("fact claim silently widens the utterance's citations")
        if set(claim.get("claim_locations", ())) - set(script[uid].get("claim_locations", ())):
            raise ValueError("fact claim silently widens the utterance's statement citations")
        unseen[uid].difference_update(claim.get("claim_locations", ()))
        if claim["verdict"] != "supported":
            # Two different assertions in one utterance can fail for different reasons.
            matching = any(row["location"] == location(uid) and
                           (not packet or (row["kind"] == claim["verdict"]
                                           and row["quote"].strip() == claim["quote"].strip()))
                           for row in findings)
            if not matching:
                findings.append(finding(claim["verdict"] if packet else "unsupported",
                                        location(uid), claim["quote"], claim["basis"],
                                        ("Revise the wording to match the lesson and evidence." if packet else
                                         "Revise the utterance to match its cited facts."),
                                        claim.get("fact_ids"), owner="narration", source="review"))
                if "claim_locations" in claim:
                    findings[-1]["claim_locations"] = claim["claim_locations"]
    if not findings and any(unseen.values()):
        raise ValueError("spoken review omitted a statement citation from its claims")
    if packet and not findings:
        # Retain actual objections even if their quotes omit a different value.
        for uid, row in script.items():
            check_number_coverage(uid, row["text"], spans[uid])
    quoted = packet_quote if packet else quote_in
    for row in findings:
        if row["location"] not in locations:
            raise ValueError(f"fact finding has an invalid location: {row['location']}")
        uid = locations[row["location"]]
        if not quoted(row["quote"], script[uid]["text"]):
            raise ValueError(f"fact finding quote is not exact: {row['quote']!r}")
        if set(row.get("fact_ids", ())) - ledger["facts"].keys():
            raise ValueError("fact finding cites an undefined fact")
        if (row["kind"] == "missing_citation" and set(row["fact_ids"]) <= set(script[uid]["fact_ids"])
                and set(row.get("claim_locations", ())) <= set(script[uid].get("claim_locations", ()))):
            raise ValueError("missing_citation finding names only references the utterance already cites")
    return {"status": "reject" if findings else "accept", "claims": claims,
            "findings": findings, "deterministic": []}


def check_prose_review(review, narration, ledger, duration, estimate):
    validate(review_schema(ledger, PROSE_REVIEW), review)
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
        if set(row.get("fact_ids", ())) - ledger["facts"].keys():
            raise ValueError("prose finding cites an undefined fact")
        if row["location"].startswith("script/"):
            uid = row["location"].split("/", 1)[1]
            if uid not in script or not quote_in(row["quote"], script[uid]["text"]):
                raise ValueError(f"prose finding quote is not exact: {row['quote']!r}")
        elif row["location"] == "brief":
            if not teaching_quote(row["quote"], ledger):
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
    validate(review_schema(ledger, CUE_REVIEW), review)
    packet = "evidence_policy" in ledger
    quoted = packet_quote if packet else quote_in

    def same_phrase(quote, phrase):
        return quote == phrase if packet else folded(quote) == folded(phrase)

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
        if not same_phrase(row["cue_quote"], beat["phrase"]):
            raise ValueError(f"cue quote differs from the beat phrase: {row['cue_quote']!r}")
        span = quoted(row["description_quote"], beat["description"])
        if not span:
            raise ValueError(f"cue description quote is not exact: {row['description_quote']!r}")
        if packet and not findings:
            check_number_coverage(beat["id"], beat["description"], [span])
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
        if set(row.get("fact_ids", ())) - ledger["facts"].keys():
            raise ValueError("cue finding cites an undefined fact")
        if row["location"].startswith("beats/"):
            bid = row["location"].split("/", 1)[1]
            if bid not in beats or not (quoted(row["quote"], beats[bid]["description"])
                                        or same_phrase(row["quote"], beats[bid]["phrase"])):
                raise ValueError(f"cue finding quote is not exact: {row['quote']!r}")
        elif row["location"].startswith("relationships/"):
            rid = row["location"].split("/", 1)[1]
            if rid not in relationships or not quoted(row["quote"], relationships[rid]["description"]):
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


def verify_packet_gaps(call, out, ledger, findings, revision):
    """Return a disputed omission to narration only if the lesson contains the missing words."""
    name = f"verify-brief-gap-{revision:02d}"
    packet = {**learning_task(ledger), "brief": ledger["content"],
              "observations": [{"index": i, "observation": item["observation"], "quote": item["quote"]}
                               for i, item in enumerate(findings, 1)]}
    count = len(findings)
    schema = obj(decisions=seq(obj(index={"type": "integer", "minimum": 1, "maximum": count},
                                   status=choices("present", "absent", "uncertain"),
                                   quote={"anyOf": [TEXT, {"type": "null"}]}), count, count))
    result, used = call_validated(call, name, skill_path("verify-gap.md", ledger), packet, schema, 900, out)
    rows = validate(schema, result)["decisions"]
    # Preserve the call receipt under its original name, including on an invalid decision.
    save(out / f"{name}-result.json", {"call": used, "decision": result, "findings": findings})
    decisions = {int(r["index"]): r for r in rows}
    if len(decisions) != count:
        raise Stop("reviewer_error", "gap review must decide each observation once",
                   findings=findings, diagnosis="reviewer")
    for i, row in decisions.items():
        if row["status"] == "present" and not teaching_quote(row["quote"], ledger):
            raise Stop("reviewer_error", f"gap {i} lacks an exact quotation from one teaching field",
                       findings=findings, diagnosis="reviewer")
    unresolved = [findings[i-1] for i, row in decisions.items() if row["status"] != "present"]
    if unresolved:
        raise Stop("reviewer_error", "story review could not recover the disputed explanation from the brief",
                   findings=unresolved, diagnosis="intake-reviewer")
    for i, item in enumerate(findings, 1):
        item.update(owner="narration", verified_in_brief={"quote": decisions[i]["quote"]})


def verify_brief_gaps(call, out, ledger, findings, revision):
    if "evidence_policy" in ledger:
        return verify_packet_gaps(call, out, ledger, findings, revision)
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
    save(out / f"verify-brief-gap-{revision:02d}-result.json",
         {"call": used, "decision": decision, "findings": findings})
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


def topic_configuration(call, args, directory, out, topic, ledger):
    if not 0 <= args.repair_rounds <= MAX_REPAIRS:
        raise ValueError(f"repair rounds must be 0..{MAX_REPAIRS}")
    budget = ledger.get("packet_budget") or story_budget(directory, out, ledger["bundle_sha256"])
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
        "skills": skill_hashes(ledger),
        "model": call.identity,
    }


def story_version(ledger):
    if "evidence_policy" in ledger:
        return "StoryCues/3"
    return "StoryCues/2" if "claim_support" in ledger else "StoryCues/1"


def reviewed_story(ledger, configuration, intake, narration, cues, decision):
    """Assemble the final from the exact authoring outputs and the three review decisions."""
    if (decision["status"] != "accepted" or decision["findings"]
            or digest(narration) != decision["narration_sha256"] or digest(cues) != decision["cues_sha256"]):
        raise ValueError("authoring outputs differ from the accepted attempt")
    final = {
        "schema_version": story_version(ledger),
        "topic": configuration["topic"],
        "bundle_sha256": ledger["bundle_sha256"],
        "brief_sha256": ledger["brief_sha256"],
        "title": narration["title"],
        "voice_direction": narration["voice_direction"],
        "script": narration["script"],
        "beats": cues["beats"],
        "signature": configuration["signature"],
        "duration": decision["duration"],
        "ledger": story_ledger(ledger),
        "intake": intake,
        "reviews": {"facts": decision["fact_review_sha256"], "prose": decision["prose_review_sha256"],
                    "cues": decision["cue_review_sha256"]},
        "configuration_sha256": digest(configuration),
    }
    return {**final, "story_sha256": digest(final)}


def saved_packet_story(out, ledger, state, decision):
    """Rebuild independently of final.json. A cue repair can reuse earlier narration."""
    def authored(kind):
        name = decision[kind + "_call"]
        match = re.fullmatch(rf"author-{kind}-([0-9]{{2}})(?:-retry1)?", name)
        if (not match or not 1 <= int(match[1]) <= decision["attempt"]
                or kind == "cues" and int(match[1]) != decision["attempt"]):
            raise ValueError(f"invalid {kind} call on accepted attempt")
        return read(out / f"{kind}-{match[1]}.json")

    try:
        configuration = read(out / "configuration.json")
        intake = read(out / "intake.json")
        if (digest(configuration) != state["configuration_sha256"] or configuration["topic"] != state["topic"]
                or configuration["bundle_sha256"] != ledger["bundle_sha256"]
                or configuration["repair_budget"] != ledger["packet_budget"]
                or state["bundle_sha256"] != ledger["bundle_sha256"] or state["brief_sha256"] != ledger["brief_sha256"]
                or intake != state["intake"] or digest(intake) != state["intake_sha256"]
                or intake["ledger_sha256"] != digest(story_ledger(ledger))):
            raise ValueError("accepted attempt has different intake or configuration")
        return reviewed_story(ledger, configuration, intake, authored("narration"), authored("cues"), decision)
    except (OSError, KeyError, TypeError) as error:
        raise ValueError("missing or invalid record for accepted attempt") from error


def verify_story_budget(budget, state, ledger, out):
    if "evidence_policy" not in ledger:
        verify_budget(budget, state)
        for row in state.get("repair_tickets", ()):
            if not 1 <= row["ticket"] <= len(state["repair_history"]):
                raise ValueError("a story repair ticket is missing from the receipt")
        return

    tickets, attempts = state.get("repair_tickets"), state.get("attempts")
    for rows, start in ((tickets, 2), (attempts, 1)):
        if not isinstance(rows, list) or any(
                not isinstance(row, dict) or type(row.get("attempt")) is not int or row["attempt"] != n
                for n, row in enumerate(rows, start)):
            raise ValueError("invalid story repair or attempt sequence")
    # A charged authoring call can fail before it produces a completed attempt.
    if not len(tickets) <= len(attempts) <= len(tickets) + 1:
        raise ValueError("a story repair ticket is missing from the receipt")
    charges = [(r.get("ticket"), str(out.resolve()), "story_revision", r["attempt"]) for r in tickets]
    verify_budget(budget, state, charges=charges)
    previous = ledger["prior_tickets"]
    if (state.get("evidence_policy") != ledger["evidence_policy"] or state.get("qualification_credit") != 0
            or state.get("delivery_authorized") is not False or state.get("render_submitted") is not False
            or state["repair_history"][:len(previous)] != previous):
        raise ValueError("packet trial policy or prior tickets changed")
    if state.get("status") == "accepted":
        n = len(attempts)
        path = out / f"attempt-{n:02d}.json"
        decision = read(path) if path.is_file() else {}
        if (n != len(tickets) + 1 or attempts[-1] != {"attempt": n, "status": "accepted", "findings": []}
                or state.get("findings") != []
                or decision.get("attempt") != n or decision.get("status") != "accepted"
                or decision.get("repair_sha256") != digest([state["repair_history"], tickets])):
            raise ValueError("story receipt differs from the accepted attempt")
        expected = saved_packet_story(out, ledger, state, decision)
        final = out / "final.json"
        if (not final.is_file() or digest(read(final)) != digest(expected)
                or state.get("final_sha256") != expected["story_sha256"]
                or state.get("duration") != expected["duration"]):
            raise ValueError("final story differs from the accepted attempt")
    elif (out / "terminal-outcome.json").is_file() and (out / "final.json").exists():
        raise ValueError("packet trial final has no accepted attempt")


def run_topic(call, args, directory, out, topic):
    out.mkdir(parents=True, exist_ok=True)
    ledger = build_ledger(read(directory / "bundle.json"), directory)
    configuration = topic_configuration(call, args, directory, out, topic, ledger)
    duration, rate, signature = (configuration[k] for k in ("duration", "speaking_rate_wpm", "signature"))
    budget = configuration["repair_budget"]
    rounds = configuration["repair_rounds"]
    config_path = out / "configuration.json"
    if config_path.exists() and read(config_path) != configuration:
        raise ValueError("story qualification configuration changed; use a new run directory")
    terminal = out / "terminal-outcome.json"
    if terminal.exists():
        state = read(terminal)
        verify_story_budget(budget, state, ledger, out)
        if (not config_path.is_file() or state.get("configuration_sha256") != digest(configuration)
                or state.get("bundle_sha256") != ledger["bundle_sha256"]):
            raise ValueError(f"{topic}: cannot resume with a different bundle or story configuration")
        if state.get("status") == "accepted":
            story = read(out / "final.json")
            findings, _ = audit_checks(story, ledger, duration, final=True, expected_sha256=state["final_sha256"])
            if findings:
                raise ValueError(f"{topic}: accepted story no longer matches its review")
        return state
    save(config_path, configuration)
    state = {"status": "withheld", "topic": topic, "bundle_sha256": ledger["bundle_sha256"],
             "brief_sha256": ledger["brief_sha256"],
             "configuration_sha256": digest(configuration), "attempts": [], "repair_tickets": [],
             "repair_budget": budget, "repair_history": ticket_history(budget),
             "render_submitted": False, "delivery_authorized": False,
             "model": call.identity}
    if "evidence_policy" in ledger:
        state.update(evidence_policy=ledger["evidence_policy"], qualification_credit=0)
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
                verify_story_budget(budget, state, ledger, out)
                ticket = claim(Path(budget["ledger"]), str(out.resolve()), "story_revision", attempt)
                if ticket is None:
                    raise Stop("repair_budget_exhausted", "No shared content repairs remain.",
                               findings=last, diagnosis=_diagnose(last))
                verify_budget(budget, state)
                state["repair_history"] = ticket_history(budget)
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
                call, out, f"review-facts-{attempt:02d}", skill_path("review-facts.md", ledger),
                fact_review_packet(ledger, narration), fact_review_schema(ledger), narration_review_tokens,
                lambda value: check_fact_review(value, narration, ledger))
            prose_review, prose_call = review_call(
                call, out, f"review-prose-{attempt:02d}", SKILLS / "review-prose.md",
                prose_review_packet(ledger, narration, state, duration, estimate, words),
                review_schema(ledger, PROSE_REVIEW), narration_review_tokens,
                lambda value: check_prose_review(value, narration, ledger, duration, estimate))
            cue_review, cue_review_call = review_call(
                call, out, f"review-cues-{attempt:02d}", SKILLS / "review-cues.md",
                cue_review_packet(ledger, narration, cues, duration), review_schema(ledger, CUE_REVIEW),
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
            if "evidence_policy" in ledger:
                decision["repair_sha256"] = digest([state["repair_history"], state["repair_tickets"]])
            save(out / f"attempt-{attempt:02d}.json", decision)
            if decision["status"] == "accepted":
                verify_story_budget(budget, state, ledger, out)
                final = reviewed_story(ledger, configuration, state["intake"], narration, cues, decision)
                if "evidence_policy" in ledger and final != saved_packet_story(out, ledger, state, decision):
                    raise ValueError("draft differs from the accepted attempt")
                state["attempts"].append({"attempt": attempt, "status": "accepted", "findings": []})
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
    verify_story_budget(budget, state, ledger, out)
    if "evidence_policy" not in ledger:
        state["repair_history"] = ticket_history(budget)
    save(terminal, state)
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
    version = story_version(ledger)
    if (final or "schema_version" in story or "ledger" in story) and (
            story.get("schema_version") != version or story.get("brief_sha256") != ledger["brief_sha256"]
            or story.get("bundle_sha256") != ledger["bundle_sha256"]
            or story.get("ledger") != story_ledger(ledger)
            or "evidence_policy" in ledger and story.get("intake", {}).get("ledger_sha256") != digest(story["ledger"])):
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
    if not args.bundle.is_dir() and args.bundle.resolve() != (directory / "bundle.json").resolve():
        raise ValueError("supply the brief directory or its bundle.json")
    document = read(directory / "bundle.json")
    trial = build_ledger(document, directory) if packet_trial(document) else None
    budget = trial["packet_budget"] if trial else story_budget(directory, out, digest(document))
    terminal = out / "terminal-outcome.json"
    if terminal.exists():
        verify_story_budget(budget, read(terminal), trial or {}, out)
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
            if not terminal.exists():
                save(terminal, state)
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
    for topic, relative in cases.items():
        if (not only or topic in only) and packet_trial(read(args.root / relative / "bundle.json")):
            raise ValueError("a packet trial cannot supply a benchmark approval")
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
            topic_call = clone_call(call, topic_out)
            try:
                state = run_topic(topic_call, args, args.root / relative, topic_out, topic)
            except Exception as error:
                if terminal.exists():
                    raise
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
            if "evidence_policy" in ledger:
                verify_story_budget(ledger["packet_budget"], terminal, ledger, topic_out)
                if (story_path == final) != (terminal.get("status") == "accepted"):
                    raise ValueError("packet trial final and acceptance receipt disagree")
            duration = duration_budget(ledger["request"]["delivery"], configuration["speaking_rate_wpm"],
                                       configuration["min_seconds"], configuration["max_seconds"])
            deterministic, metrics = audit_checks(story, ledger, duration, final=story_path == final,
                                                  expected_sha256=terminal.get("final_sha256"))
            packet = {
                **story_context(ledger),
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
                if "evidence_policy" in ledger:
                    results[topic].update(evidence_policy=ledger["evidence_policy"], qualification_credit=0)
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
