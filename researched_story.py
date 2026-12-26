"""Independent content intake, mandatory local authoring and private MP4 review."""
from dataclasses import dataclass
from argparse import Namespace
from fractions import Fraction
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import textwrap
import time
from urllib.error import URLError

import briefgen
from briefgen.contracts import (CRITIQUE, ID, IDS, REQUEST, TEXT, check_brief, choices,
                                digest, index, obj, read, request_input, save, seq, validate, verify_snapshots)
from briefgen.runtime import Calls, model_server, sha

SKILLS = Path(__file__).resolve().parent / "skills/researched-writer/v1"
POINT = {"type": "array", "items": {"type": "number", "minimum": .04, "maximum": .96},
         "minItems": 2, "maxItems": 2}
MARK = {"anyOf": [obj(type=choices("text"), at=POINT, text=TEXT),
                  obj(type=choices("shape"), at=POINT, shape=choices("disc", "rect"),
                      extent=POINT, ink=choices("ink", "accent", "pale")),
                  obj(type=choices("segment"), **{"from": POINT, "to": POINT},
                      ink=choices("ink", "accent", "pale"))]}
UTTERANCE = obj(id=ID, text=TEXT, fact_ids=seq(ID),
                pause_after_ms={"type": "integer", "minimum": 0, "maximum": 2000})
BEAT = obj(id=ID, utterance_id=ID, phrase=TEXT, description=TEXT,
           relationship_ids=seq(ID), overlays=seq(MARK, 1, 16))
CANDIDATE = obj(title=TEXT, voice_direction=TEXT, script=seq(UTTERANCE, 3, 13),
                beats=seq(BEAT, 3, 8), chapter_two=ID)
COMPACT_BEAT = {**BEAT, "properties": {**BEAT["properties"], "overlays": seq(MARK, 1, 8)}}
COMPACT_CANDIDATE = {**CANDIDATE, "properties": {**CANDIDATE["properties"],
                     "beats": seq(COMPACT_BEAT, 3, 5), "script": seq(UTTERANCE, 3, 8)}}
MARK_BEAT = obj(id=ID, utterance_id=ID, phrase=TEXT, description=TEXT,
                relationship_ids=seq(ID), marks=seq(TEXT, 1, 10))
MARK_CANDIDATE = obj(title=TEXT, voice_direction=TEXT, script=seq(UTTERANCE, 3, 8),
                     beats=seq(MARK_BEAT, 3, 5))
PLAN_BEAT = obj(id=ID, utterance_id=ID, phrase=TEXT, description=TEXT, relationship_ids=seq(ID))
PLAN_CANDIDATE = obj(title=TEXT, voice_direction=TEXT, script=seq(UTTERANCE, 3, 8),
                     beats=seq(PLAN_BEAT, 3, 5))
SIMPLE_MARK = obj(form=choices("text", "line", "disc", "rect"),
                  points=seq({"type": "number"}, 2, 4), label={"type": "string"},
                  ink=choices("ink", "accent", "pale"))
LAYOUT = obj(panels=seq(obj(id=ID, shapes=seq(SIMPLE_MARK, 1, 9)), 3, 5))
RAY_GEOMETRY = obj(emitter=seq({"type": "number"}, 3, 3), disk=seq({"type": "number"}, 3, 3),
                   screen=seq({"type": "number"}, 2, 2), labels=seq(TEXT, 3, 3),
                   require_partial={"type": "boolean"})
PANEL_LAYOUT = obj(shapes=seq(SIMPLE_MARK, 0, 9), rays={"anyOf": [RAY_GEOMETRY, {"type": "null"}]})
METER = obj(object=TEXT, readings=seq(obj(label=TEXT, display=TEXT, focus={"type": "boolean"}), 1, 3))
EXACT_LAYOUT = {"anyOf": [obj(kind=choices("shapes"), shapes=seq(SIMPLE_MARK, 1, 9)),
                          obj(kind=choices("ray-paths"), **RAY_GEOMETRY["properties"]),
                          obj(kind=choices("meters"), meters=seq(METER, 2, 2))]}
RESOLVED_LAYOUT = {"anyOf": [EXACT_LAYOUT["anyOf"][0], EXACT_LAYOUT["anyOf"][2],
                             obj(kind=choices("ray-paths"), **RAY_GEOMETRY["properties"],
                                 target_mode=choices("fixed", "nearest-partial"))]}
BAND_LAYOUT = {"anyOf": [*RESOLVED_LAYOUT["anyOf"],
                          obj(kind=choices("shadow-bands"), scene=seq({"type": "number"}, 6, 6),
                              widths=seq({"type": "number"}, 2, 2), labels=seq(TEXT, 2, 2))]}
NORM = {"type": "number", "minimum": 0.02, "maximum": 0.98}
TYPED_MARK = {"anyOf": [
    obj(form=choices("text"), points=seq(NORM, 2, 2), label=TEXT, ink=choices("ink", "accent", "pale")),
    obj(form=choices("line", "disc", "rect"), points=seq(NORM, 4, 4), label=choices(""),
        ink=choices("ink", "accent", "pale")),
]}
TYPED_BAND_LAYOUT = {"anyOf": [obj(kind=choices("shapes"), shapes=seq(TYPED_MARK, 1, 9)),
                                *BAND_LAYOUT["anyOf"][1:]]}
FITTED_BAND_LAYOUT = {"anyOf": [*TYPED_BAND_LAYOUT["anyOf"][:-1],
                                obj(**BAND_LAYOUT["anyOf"][-1]["properties"], framing=choices("shared-fit"))]}
NUMBERED_PLAN = obj(title=TEXT, voice_direction=TEXT,
                    script=seq(obj(text=TEXT, fact_ids=seq(ID),
                                   pause_after_ms=UTTERANCE["properties"]["pause_after_ms"]), 3, 8),
                    beats=seq(obj(line_number={"type": "integer", "minimum": 1, "maximum": 8},
                                  phrase=TEXT, description=TEXT, relationship_ids=seq(ID)), 3, 5))
INLINE_PLAN = obj(title=TEXT, voice_direction=TEXT, script=seq(
    obj(**NUMBERED_PLAN["properties"]["script"]["items"]["properties"],
        visual_beats=seq(obj(phrase=TEXT, description=TEXT, relationship_ids=seq(ID)), 0, 2)), 3, 8))
VISUAL_SECTIONS = obj(title=TEXT, voice_direction=TEXT, sections=seq(
    obj(**NUMBERED_PLAN["properties"]["script"]["items"]["properties"],
        description=TEXT, relationship_ids=seq(ID)), 3, 5))
DIRECTED_SECTIONS = obj(title=TEXT, voice_direction=TEXT, sections=seq(
    obj(**VISUAL_SECTIONS["properties"]["sections"]["items"]["properties"],
        visual_kind=choices("shapes", "meters", "ray-paths", "shadow-bands")), 3, 5))
DIRECTED_ARC_SECTION = DIRECTED_SECTIONS["properties"]["sections"]["items"]
DIRECTED_ARC = obj(
    title=TEXT, voice_direction=TEXT,
    opening=obj(**{**DIRECTED_ARC_SECTION["properties"], "visual_kind": choices("shapes")}),
    evidence=DIRECTED_ARC_SECTION,
    payoff=DIRECTED_ARC_SECTION,
)
DIRECTED_LAYOUTS = {
    schema["properties"]["kind"]["enum"][0]: schema for schema in FITTED_BAND_LAYOUT["anyOf"]
}
DIRECTED_LAYOUTS["ray-paths"] = obj(**{
    **DIRECTED_LAYOUTS["ray-paths"]["properties"],
    "require_partial": {"const": True}, "target_mode": choices("nearest-partial"),
})
BOX_MARK = obj(form=choices("disc", "rect"), ink=choices("ink", "accent", "pale"),
               left=NORM, top=NORM, right=NORM, bottom=NORM)
BOX_LAYOUT = obj(kind=choices("shapes"), shapes=seq({"anyOf": [
    TYPED_MARK["anyOf"][0],
    obj(form=choices("line"), points=seq(NORM, 4, 4), label=choices(""), ink=choices("ink", "accent", "pale")),
    BOX_MARK,
]}, 1, 9))
RULE_CARD = obj(kind=choices("rule-card"), rows=seq(
    {"type": "string", "minLength": 1, "maxLength": 24}, 2, 4))
CHECKS = obj(requirements=seq(obj(id=ID, question=TEXT, fact_ids=IDS), 1, 12))
MEDIA_REVIEW = obj(status=choices("draft_ready", "withheld"),
                   findings=seq(obj(requirement_id=ID, beat_id=ID,
                                    observation=TEXT, consequence=TEXT), 1, 12))
BRIDGE = obj(question=TEXT, quote={"type": "string"}, findings=seq(
    CRITIQUE["properties"]["findings"]["items"], 0, 2))


@dataclass
class Stop(Exception):
    status: str
    reason: str


def observed_arithmetic(observation):
    equations = []
    value = r"(\d+(?:\.\d+)?)"
    for match in re.finditer(rf"(?<![\w.]){value}\s*[/÷]\s*{value}\s*=\s*{value}\s*%", observation):
        numerator, denominator, stated = map(Fraction, match.groups())
        actual = numerator * 100 / denominator if denominator else None
        equations.append({"shown": match.group(), "checked_percent": str(actual) if actual is not None else None,
                          "correct": actual == stated})
    return equations


def mark_overlay(mark):
    parts = mark.split("|")
    kind = parts[0].strip()
    args = [part.strip() for part in parts[1:]]
    if kind == "text" and len(args) == 3:
        x, y, label = args
        if not label:
            raise ValueError("empty authored label")
        return {"type": "text", "at": [float(x), float(y)], "text": label}
    if len(args) == 5:
        x, y, u, v, ink = args
        if ink not in {"ink", "accent", "pale"}:
            raise ValueError("unknown diagram ink")
        first, second = [float(x), float(y)], [float(u), float(v)]
        if kind == "line":
            return {"type": "segment", "from": first, "to": second, "ink": ink}
        if kind in {"disc", "rect"}:
            return {"type": "shape", "shape": kind, "at": first, "extent": second, "ink": ink}
    raise ValueError(f"unrecognized authored diagram command: {mark[:80]}")


def layout_overlay(mark):
    form, ink = mark["form"], mark["ink"]
    if form in {"disc", "rect"} and "left" in mark:
        left, top, right, bottom = (mark[key] for key in ("left", "top", "right", "bottom"))
        if left >= right or top >= bottom:
            raise ValueError("authored shape bounds must be ordered left to right and top to bottom")
        return {"type": "shape", "shape": form, "at": [(left + right) / 2, (top + bottom) / 2],
                "extent": [right - left, bottom - top], "ink": ink}
    points = mark["points"]
    if form == "text" and len(points) == 2 and mark["label"].strip():
        return {"type": "text", "at": points, "text": mark["label"]}
    if len(points) == 4:
        if form == "line":
            return {"type": "segment", "from": points[:2], "to": points[2:], "ink": ink}
        if form in {"disc", "rect"}:
            return {"type": "shape", "shape": form, "at": points[:2], "extent": points[2:], "ink": ink}
    raise ValueError("authored diagram mark has the wrong number of coordinates or an empty label")


SPOKEN_DIVISION = re.compile(
    r"\b(?P<value>[0-9]{1,8}) divided by (?P<divisor>[0-9]{1,8}) "
    r"(?P<reveal>(?:equals|is) (?P<result>[0-9]{1,8}(?:\.[0-9]{1,6})?))(?!\d|\.[0-9])", re.I)


def spoken_division_card(spoken):
    match = SPOKEN_DIVISION.search(spoken)
    if not match:
        return None
    value, divisor, displayed = match["value"], match["divisor"], match["result"]
    result = Fraction(displayed)
    if int(divisor) == 0 or result != Fraction(int(value), int(divisor)):
        raise ValueError("the pronounced division contradicts its computed result")
    equation = f"{value} ÷ {divisor} = {displayed}"
    if len(equation) > 24:
        raise ValueError("the worked equation is too long for a rule card")
    suffix = spoken[match.end():]
    rows = [equation]
    if re.match(r"\s*(?:,\s*which|\.\s*(?:that|it))\s+is not a whole number\b", suffix, re.I):
        if result.denominator == 1:
            raise ValueError("the spoken whole-number decision contradicts its computed result")
        rows.append("Not a whole number")
    return rows


def compile_layout(layout, spoken=""):
    kind = layout["kind"]
    if kind == "rule-card":
        rows = spoken_division_card(spoken) or [line.strip() for line in layout["rows"]]
        if any(not line for line in rows) or len(set(rows)) != len(rows):
            raise ValueError("rule card requires distinct nonempty labels")
        return {"overlays": [{"type": "text", "at": [.5, .23 + .16 * i], "text": row}
                             for i, row in enumerate(rows)]}
    if kind == "shapes":
        return {"overlays": [layout_overlay(shape) for shape in layout["shapes"]]}
    return {"diagram": {"operation": kind, **{k: value for k, value in layout.items() if k != "kind"}},
            "overlays": []}


def complete_sentence_card(sentences):
    top = .24
    overlays = []
    for sentence in sentences:
        lines = textwrap.wrap(sentence, width=28, break_long_words=False, break_on_hyphens=False)
        for line in lines:
            overlays.append({"type": "text", "role": "support", "at": [.5, top], "text": line})
            top += .055
        top += .07
    return {"overlays": overlays}


def compile_visual_sequence(draft, layouts, *, timed_arithmetic=False, framing_question=None):
    script = index(draft["script"])
    compiled = []
    for i, beat in enumerate(draft["beats"]):
        layout = layouts[beat["id"]]
        spoken = script[beat["utterance_id"]]["text"]
        sentences = []
        division = SPOKEN_DIVISION.search(spoken) if layout["kind"] == "rule-card" else None
        if framing_question and layout["kind"] == "rule-card" and not division:
            if i == 0 and len(framing_question) <= 72:
                sentences = [framing_question]
            elif i == len(draft["beats"]) - 1:
                sentences = [sentence for sentence in re.split(r"(?<=[.!?])\s+", spoken.strip())
                             if sentence.endswith(".") and len(sentence) <= 72][:2]
        panel = complete_sentence_card(sentences) if sentences else compile_layout(layout, spoken)
        match = division if timed_arithmetic else None
        if not match:
            compiled.append({**beat, **panel})
            continue
        question = compile_layout({"kind": "rule-card",
                                   "rows": [f"{match['value']} ÷ {match['divisor']} = ?"]})
        compiled.append({**beat, **question})
        compiled.append({**beat, **panel, "id": f"{beat['id']}-answer", "phrase": match["reveal"]})
    return {**draft, "beats": compiled}


def number_plan(draft):
    script = [{"id": f"line-{i}", **line} for i, line in enumerate(draft["script"], 1)]
    beats = []
    for i, beat in enumerate(draft["beats"], 1):
        if beat["line_number"] > len(script):
            raise ValueError("authored cue refers to a line that does not exist")
        beats.append({"id": f"beat-{i}", "utterance_id": f"line-{beat['line_number']}",
                      **{k: v for k, v in beat.items() if k != "line_number"}})
    return {**draft, "script": script, "beats": beats}


def inline_to_numbered(draft):
    script, beats = [], []
    for number, line in enumerate(draft["script"], 1):
        script.append({key: item for key, item in line.items() if key != "visual_beats"})
        beats.extend({"line_number": number, **note} for note in line["visual_beats"])
    if not 3 <= len(beats) <= 5:
        raise ValueError("author between three and five visible beats across the spoken lines")
    return {**draft, "script": script, "beats": beats}


def sections_to_numbered(draft):
    script, beats = [], []
    for number, section in enumerate(draft["sections"], 1):
        script.append({key: section[key] for key in ("text", "fact_ids", "pause_after_ms")})
        words = re.findall(r"\b[\w'-]+\b", section["text"])
        if not words:
            raise ValueError(f"section {number}: no measurable spoken words")
        folded = [word.casefold() for word in words]
        cue_length = min(3, len(words))
        while any(folded[offset:offset + cue_length] == folded[:cue_length]
                  for offset in range(1, len(words) - cue_length + 1)):
            cue_length += 1
        beats.append({"line_number": number, "phrase": " ".join(words[:cue_length]),
                      "description": section["description"], "relationship_ids": section["relationship_ids"]})
        if "visual_kind" in section:
            beats[-1]["visual_kind"] = section["visual_kind"]
    return {**draft, "script": script, "beats": beats}


def bound_story_schema(schema, content):
    from copy import deepcopy

    bound = deepcopy(schema)
    fields = bound["properties"]
    if "opening" in fields:
        for section in ("opening", "evidence", "payoff"):
            spoken = fields[section]["properties"]
            spoken["fact_ids"] = seq(choices(*index(content["facts"])))
            spoken["relationship_ids"] = seq(choices(*index(content["visible_relationships"])),
                                             0 if section == "opening" else 1)
        return bound
    spoken = fields.get("script", fields.get("sections"))["items"]["properties"]
    spoken["fact_ids"] = seq(choices(*index(content["facts"])))
    if "sections" in fields:
        spoken["relationship_ids"] = seq(choices(*index(content["visible_relationships"])))
        return bound
    visual_beats = (fields["beats"] if "beats" in fields else
                    fields["script"]["items"]["properties"]["visual_beats"])
    visual_beats["items"]["properties"]["relationship_ids"] = seq(choices(*index(content["visible_relationships"])))
    return bound


def validate_cue_sequence(script, beats):
    order = list(script)
    positions = []
    for i, beat in enumerate(beats.values()):
        uid = beat["utterance_id"]
        if uid not in script:
            raise ValueError(f"{beat['id']}: unknown cue utterance")
        phrase = beat["phrase"].strip()
        cue_words = re.findall(r"\b[\w'-]+\b", phrase.casefold())
        line = script[uid]["text"]
        words = re.findall(r"\b[\w'-]+\b", line.casefold())
        occurrences = [offset for offset in range(len(words)) if words[offset:offset+len(cue_words)] == cue_words]
        if not i:
            positions.append((order.index(uid), -1))
        elif len(occurrences) != 1 or not cue_words:
            raise ValueError(f"{beat['id']}: cue {phrase!r} must occur verbatim exactly once in its utterance: {line}")
        else:
            positions.append((order.index(uid), occurrences[0]))
    if not positions or positions[0] != (0, -1) or positions != sorted(set(positions)):
        raise ValueError("visual beats must advance through distinct spoken cues from the opening")


def check_meter_measurements(diagram, facts):
    """Reject invented displayed numerals; entity/scope need semantic review too."""
    def numbers(text):
        return set(re.findall(r"(?<![\w.])-?\d+(?:\.\d+)?(?![\d.])", text))

    allowed = set().union(*(numbers(item["proposition"]) for item in facts.values()))
    for meter in diagram["meters"]:
        for reading in meter["readings"]:
            missing = numbers(reading["display"]) - allowed
            if missing:
                raise ValueError(f"{meter['object']}: display {reading['display']!r} adds "
                                 f"unapproved measurements: {', '.join(sorted(missing))}")


def check_distinct_visible_beats(beats):
    last = None
    for beat in beats:
        panel = beat["panel"]
        visual = (panel["daily"]["data"] if "daily" in panel else panel["overlays"])
        current = digest(visual)
        if current == last:
            raise ValueError(f"{beat['id']}: authored visible change repeats the preceding drawing")
        last = current


def check_spoken_case(reference, script):
    """Preserve the explicit numeric inputs of the accepted worked example."""
    def numerals(text):
        pattern = r"(?<![\w.])[-−]?(?:[0-9]{1,3}(?:,[0-9]{3})+|[0-9]+)(?:\.[0-9]+)?(?![\w]|\.[0-9])"
        return {token.replace(",", "").replace("−", "-") for token in re.findall(pattern, text)}

    expected = numerals(reference["scenario"])
    present = set().union(*(numerals(row["text"]) for row in script))
    if missing := expected - present:
        raise ValueError("narration omitted approved worked-case values: " + ", ".join(sorted(missing)))


def repeated_rendered_panels(manifest, decoded):
    cue_by_id = index(decoded["cues"])
    panels = manifest["panels"]
    return [{"beat_id": panel["id"], "seconds": cue_by_id[panel["id"]]["seconds"],
             "reason": "The renderer held the same drawing across this required change."}
            for previous, panel in zip(panels, panels[1:]) if previous["sha256"] == panel["sha256"]]


def project(args, request, content, draft, evidence=None):
    from storygen import validate_native

    script, beats = index(draft["script"]), index(draft["beats"])
    facts = index(content["facts"])
    relationships = index(content["visible_relationships"])
    chapter_two = draft.get("chapter_two", list(script)[len(script)//2])
    if chapter_two not in list(script)[1:]:
        raise ValueError("choose the start of a later speech group")
    if any(set(line["fact_ids"]) - facts.keys() for line in script.values()):
        raise ValueError("an utterance introduces an undefined fact")
    if any(set(beat["relationship_ids"]) - relationships.keys() for beat in beats.values()):
        raise ValueError("a beat introduces an undefined visual relationship")
    shown = {item for beat in beats.values() for item in beat["relationship_ids"]}
    if relationships.keys() - shown:
        raise ValueError("one or more essential visual relationships have no authored beat")
    order = list(script)
    validate_cue_sequence(script, beats)
    timeline = []
    paper_id = "paper"
    for i, beat in enumerate(beats.values()):
        overlays = [mark_overlay(mark) for mark in beat["marks"]] if "marks" in beat else beat["overlays"]
        if len({digest(item) for item in overlays}) != len(overlays):
            raise ValueError(f"{beat['id']}: repeated identical marks obscure the evidence")
        uid = beat["utterance_id"]
        phrase = beat["phrase"].strip()
        panel = {"op": "new_scene" if i == 0 else "overlay_only", "scene_id": paper_id,
                 "objective": beat["description"], "instruction": beat["description"],
                 "overlays": overlays, "retry_budget": 0}
        diagram = beat.get("diagram")
        if beat.get("rays"):
            diagram = {"operation": "ray-paths", **beat["rays"]}
        if diagram:
            if overlays or not beat["relationship_ids"]:
                raise ValueError(f"{beat['id']}: an exact diagram needs a relationship and no generic overlays")
            if diagram["operation"] == "meters":
                check_meter_measurements(diagram, facts)
            panel = {"op": "new_scene", "scene_id": beat["id"], "objective": beat["description"],
                     "instruction": beat["description"], "retry_budget": 0,
                     "daily": {"kind": "exact", "data": diagram,
                               "obligations": [{"id": key} for key in beat["relationship_ids"]],
                               "claims": sorted({fact for key in beat["relationship_ids"]
                                                 for fact in relationships[key]["fact_ids"]})}}
        elif not i or any(list(beats.values())[i-1].get(key) for key in ("diagram", "rays")):
            panel["op"] = "new_scene"
            paper_id = f"paper-{beat['id']}"
            panel["scene_id"] = paper_id
            panel["paper_scene"] = True
        timeline.append({"id": beat["id"],
                         "cue": {"ms": 0} if not i else {"utterance_id": uid, "phrase": phrase, "occurrence": 1},
                         "panel": panel, **({"parent": list(beats)[i-1]} if panel["op"] == "overlay_only" else {})})
    delivery = request["delivery"]
    check_distinct_visible_beats(timeline)
    min_ms, max_ms = 20000, 300000
    if delivery["duration_kind"] == "hard":
        min_ms, max_ms = delivery["min_seconds"]*1000, delivery["max_seconds"]*1000
    render_payload = {
        "title": draft["title"],
        "visual": {"story_context": request["objective"], "graphic_theme": "paper",
                   "visual_signature": "Original portrait educational diagram. Warm paper, dark plum ink, gold accents, sparse typography."},
        "script": [{k: v for k, v in row.items() if k != "fact_ids"} | {"caption": row["text"]}
                   for row in script.values()],
        "beats": timeline, "chapter_starts": [order[0], chapter_two],
        "min_ms": min_ms, "max_ms": max_ms, "voice_profile": args.voice, "lesson_contract": "research/1",
        "storyboard_sha256": "0" * 64,
    }
    return validate_native(render_payload, evidence) if evidence is not None else validate_native(render_payload)


def fact_inputs(content):
    """Operands supply a cited calculation without becoming additional fact citations."""
    cited = {key for fact in content["facts"] for key in fact["evidence_ids"]}
    operands = {key for row in content["derivations"] if row["id"] in cited for key in row["operands"]}
    return cited, operands - cited


def packet_trial(bundle):
    return bundle.get("schema_version") == "PacketEvidence/1" or "reviewed_bundle" in bundle


def evidence_packet(bundle):
    from briefgen.educational_quality import check_bundle

    check_bundle(bundle)
    if packet_trial(bundle):
        raise Stop("unsupported_brief_version", "Whole-packet support is experimental and cannot enter production.")
    if bundle.get("schema_version", "BriefBundle/1") != "BriefBundle/1" or "claim_citations" in bundle:
        raise Stop("unsupported_brief_version",
                   "This production path cannot preserve citations attached to individual statements.")
    request, pack, brief = (bundle[name] for name in ("request", "evidence", "brief"))
    semantic = bundle.get("workflow") == "semantic-web-v1"
    check_brief(request, pack, brief, **({"mechanical_only": True} if semantic else {}))
    if digest(bundle["assignment"]) != pack["assignment_sha256"]:
        raise ValueError("evidence pack does not bind to the approved assignment")
    if semantic:
        return {"request": request, "content": brief["content"], "evidence": pack["passages"],
                "sources": pack["sources"], "requirements": bundle["assignment"]["requirements"]}
    content = brief["content"]
    cited, operands = fact_inputs(content)
    required = cited | operands | set(content["example"]["origin"])
    return {"request": request, "content": content, "evidence": [
        {"id": row["id"], "quote": row["quote"], "scope": row["requirements"]}
        for row in pack["passages"] if row["id"] in required]}


def presentation_content(content):
    """Give the writer the instructional dependencies without prose to recite."""
    fields = ("facts", "terms", "example", "derivations", "transfer", "visible_relationships")
    teaching_order = [
        {"id": step["id"], "fact_ids": step["fact_ids"], "requires": step["requires"]}
        for step in (content["introduction"], *content["steps"], content["conclusion"])
    ]
    return {**{key: content[key] for key in fields}, "teaching_order": teaching_order}


def story_budget(directory, out, bundle_sha256):
    """A saved approval continues its web job, including tickets spent before an intake return."""
    from briefgen.repair_budget import repair_settings, verify_budget

    approval = directory / "terminal.json"
    if not approval.exists():
        if (directory / "repair-budget.json").exists() or (directory / "repair-ledger.sqlite3").exists():
            raise ValueError("the shared job has no saved approval")
        return repair_settings(out)
    receipt = read(approval)
    if receipt.get("status") != "accepted" or receipt.get("bundle_sha256") != bundle_sha256:
        raise ValueError("saved approval differs from the supplied brief")
    budget = repair_settings(directory)
    verify_budget(budget, receipt)
    return budget


def spend_repair(ledger, stage, operation, revision):
    if ledger is not None:
        from briefgen.repair_budget import claim

        if claim(ledger, str(stage.resolve()), operation, revision) is None:
            raise Stop("repair_budget_exhausted", "No shared content repairs remain.")


def verify_intake_gaps(call, out, request, content, findings):
    """A missing-step allegation may refer to the wrong paragraph."""
    steps = [content["introduction"], *content["steps"], content["conclusion"]]
    checked = []
    for i, finding in enumerate(findings, 1):
        if finding["kind"] != "missing_step":
            checked.append(finding)
            continue
        numbers = set(re.findall(r"\b\d+(?:\.\d+)?\b", finding["observation"]))
        candidates = [row for row in steps
                      if numbers <= set(re.findall(r"\b\d+(?:\.\d+)?\b", row["explanation"]))]
        answer = {"status": "absent", "step_id": "", "quote": ""}
        if candidates:
            answer = call(f"intake-gap-{i:02d}", SKILLS.parent / "v5/verify-gap.md",
                          {"question": request["question"], "objective": request["objective"],
                           "observation": finding["observation"], "candidate_steps": candidates},
                          obj(status=choices("present", "absent", "uncertain"),
                              step_id={"type": "string"}, quote={"type": "string"}), 450)
        step = next((row for row in candidates if row["id"] == answer["step_id"]), None)
        quote = answer["quote"].strip()
        grounded = (answer["status"] == "present" and step is not None
                    and len(quote.split()) >= 5 and quote in step["explanation"]
                    and numbers <= set(re.findall(r"\b\d+(?:\.\d+)?\b", quote)))
        save(out / f"intake-gap-{i:02d}-decision.json",
             {"finding": finding, "content_sha256": digest(content), "adjudication": answer,
              "disposition": "already_present" if grounded else "retain_finding"})
        if not grounded:
            checked.append(finding)
    return checked


def verify_delivered_brief_gap(call, out, request, content, verdict, delivered):
    """Route a media rejection upstream only when it binds to a real brief gap."""
    by_beat = {row["beat_id"]: row for row in delivered}
    steps = [content["introduction"], *content["steps"], content["conclusion"]]
    finding_ids = {"type": "integer", "minimum": 1, "maximum": len(verdict["timed_findings"])}
    packet = {"mp4_sha256": verdict["mp4_sha256"], "question": request["question"],
              "objective": request["objective"], "requirements": verdict["requirements"]["requirements"],
              "steps": steps, "findings": verdict["timed_findings"], "delivered": delivered}
    decision = call("delivered-owner", SKILLS.parent / "v5/delivered-owner.md", packet,
                    obj(status=choices("brief_gap", "downstream_or_uncertain"), finding_number=finding_ids,
                        step_id=choices("", *(step["id"] for step in steps)),
                        quote={"type": "string"}, missing_inference={"type": "string"}), 850)
    event = verdict["timed_findings"][decision["finding_number"] - 1]
    observed = by_beat[event["beat_id"]]
    quote = decision["quote"].strip()
    bound = (decision["status"] == "brief_gap" and bool(decision["step_id"] and decision["missing_inference"].strip())
             and len(quote.split()) >= 4 and (quote in observed["asr"] or quote in observed["observed_pixels"]))
    disposition = "no_confirmed_brief_gap"
    findings = []
    if bound:
        confirmation = call(
            "delivered-brief-confirmation", SKILLS.parent / "v5/verify-gap.md",
            {"question": request["question"], "objective": request["objective"],
             "observation": decision["missing_inference"], "candidate_steps": steps},
            obj(status=choices("present", "absent", "uncertain"),
                step_id={"type": "string"}, quote={"type": "string"}), 450)
        if confirmation["status"] == "absent" and not (confirmation["quote"] or confirmation["step_id"]):
            findings = [{"kind": "missing_step", "location": decision["step_id"],
                         "observation": decision["missing_inference"],
                         "correction": "Explain this missing inference at the cited step.", "evidence_ids": []}]
            disposition = "return_to_brief"
    save(out / "delivered-owner-decision.json", {"mp4_sha256": verdict["mp4_sha256"],
                                                "event": event, "decision": decision, "quote_bound": bound,
                                                "disposition": disposition, "findings": findings})
    return findings


def split_brief_intake(call, packet, state):
    content, request = packet["content"], packet["request"]
    origins = {row["id"]: row["quote"] for row in packet["evidence"]}
    origins.update({row["id"]: row for row in request["material"]
                    if row["status"] in {"approved", "hypothetical"}})
    origins.update({row["id"]: row for row in content["derivations"]})
    checks = {row["id"]: {"proposition": row["proposition"], "scope": row["scope"], "cites": row["evidence_ids"]}
              for row in content["facts"]}
    citations, operands = fact_inputs(content)
    inputs = {key: origins[key] for key in sorted(operands)}
    dispute = {"reconsideration": packet["reconsideration"]} if "reconsideration" in packet else {}
    skills = SKILLS.parent / "v9"
    status = obj(status=choices("supported", "contradicted", "unsupported"), basis=TEXT)
    facts = call("story-facts-v9", skills / "check-facts.md",
                 {"facts": checks, "cited_evidence": {key: origins[key] for key in sorted(citations)},
                  **({"calculation_inputs": inputs} if inputs else {}), **dispute},
                 obj(**{key: status for key in checks}), 800)
    teaching = {
        "premises": [row["proposition"] for row in content["facts"]],
        "introduction": content["introduction"]["explanation"],
        "explanation": [row["explanation"] for row in content["steps"]],
        "conclusion": content["conclusion"]["explanation"],
        "example": content["example"],
        "transfer": content["transfer"],
    }
    lesson = call("story-teaching-v9", skills / "check-teaching.md",
                  {"question": request["question"], "brief": teaching, **dispute},
                  obj(answer=TEXT, gap={"type": ["string", "null"]}), 550)
    completeness = call("story-answer-v9", skills / "check-answer.md",
                        {"question": request["question"], "answer": lesson["answer"]},
                        obj(status=choices("complete", "incomplete"), reason=TEXT), 260)
    state.update(answer_from_brief=lesson["answer"], fact_audit=facts, completeness=completeness)
    findings = [
        {"kind": "fidelity" if judgment["status"] == "contradicted" else "missing_evidence",
         "location": f"/facts/{index}/proposition", "observation": judgment["basis"],
         "correction": judgment["basis"], "evidence_ids": checks[fact_id]["cites"]}
        for index, fact_id in enumerate(checks)
        if (judgment := facts[fact_id])["status"] != "supported"
    ]
    if completeness["status"] == "incomplete" or lesson["gap"]:
        reason = lesson["gap"] or completeness["reason"]
        findings.append({"kind": "missing_step", "location": "brief answer and reasoning", "observation": reason,
                         "correction": reason, "evidence_ids": []})
    if findings:
        state["findings"] = findings
        raise Stop("brief_repair_required", "storyteller identified a specific objection")
    return "v9"


def brief_intake(call, packet, out, state, ledger=None):
    request, content = packet["request"], packet["content"]
    intake_version = os.getenv("RESEARCHED_INTAKE_SKILL", "v1")
    if intake_version not in {"v1", "v2", "v3", "v4", "v5", "v6", "v7", "v8", "v9"}:
        raise ValueError("unknown intake skill version")
    if intake_version == "v9":
        return split_brief_intake(call, packet, state)
    if intake_version == "v8":
        from briefgen.semantic import field_text, prompt_passage

        content = packet["content"]
        finding = CRITIQUE["properties"]["findings"]["items"]
        fact_audit = {"oneOf": [
            obj(source_witness=TEXT),
            obj(material_error=finding),
        ]}
        schema = obj(requested_answer=TEXT, reasoning_witnesses=seq(obj(path=TEXT, quote=TEXT), 0, 5),
                     fact_audit=obj(**{row["id"]: fact_audit for row in content["facts"]}),
                     other_material_errors=seq(finding, 0, 3))
        review_packet = {**packet, "evidence": [prompt_passage(row) for row in packet["evidence"]]}
        result = call("story-intake-v8", SKILLS.parent / "v8/semantic-intake.md", review_packet, schema, 1800)
        findings = [audit["material_error"] for audit in result["fact_audit"].values() if "material_error" in audit]
        findings.extend(result["other_material_errors"])
        state["answer_from_brief"] = result["requested_answer"]
        state["fact_audit"] = result["fact_audit"]
        if findings:
            state["findings"] = findings
            raise Stop("brief_repair_required", "storyteller identified a specific objection")
        witnesses = result["reasoning_witnesses"]
        if not witnesses or any(
                not row["quote"].strip() or row["quote"] not in field_text(content, row["path"]) for row in witnesses):
            raise Stop("infrastructure_error", "accepted intake did not bind its reasoning to exact brief text")
        state["reasoning_witnesses"] = witnesses
        return intake_version
    if intake_version == "v7":
        findings = CRITIQUE["properties"]["findings"]["items"]
        schema = {"oneOf": [
            obj(answer=TEXT, decision=choices("accept"), locations=seq(TEXT, 1, 8)),
            obj(answer=TEXT, decision=choices("return"), findings=seq(findings, 1, 3)),
        ]}
        result = call("story-intake-v7", SKILLS.parent / "v7/semantic-intake.md", packet, schema, 1500)
        state["answer_from_brief"] = result["answer"]
        if result["decision"] == "return":
            state["findings"] = result["findings"]
            raise Stop("brief_repair_required", "storyteller identified a specific objection")
        state["reasoning_locations"] = result["locations"]
        return intake_version
    if intake_version == "v6":
        schema = obj(decision=choices("accept", "return"), answer=TEXT,
                     locations=seq(TEXT, 0, 8), findings=CRITIQUE["properties"]["findings"])
        result = call("story-intake-v6", SKILLS.parent / "v6/semantic-intake.md", packet, schema, 1500)
        if (result["decision"] == "accept") != (not result["findings"]):
            raise Stop("infrastructure_error", "intake verdict contradicts its findings")
        if result["findings"]:
            state["findings"] = result["findings"]
            raise Stop("brief_repair_required", "storyteller identified a specific objection")
        state["answer_from_brief"] = result["answer"]
        state["reasoning_locations"] = result["locations"]
        return intake_version
    independent_review = "v3" if intake_version in {"v4", "v5"} else intake_version
    accepted = call("story-intake", SKILLS.parent / independent_review / "intake.md", packet, CRITIQUE, 1300)
    if intake_version in {"v4", "v5"} and not accepted["findings"]:
        prose = [content["introduction"], *content["steps"]]
        reader_packet = {"objective": request["objective"], "audience": request["audience"], "prose": prose}
        if intake_version == "v5":
            prose.append(content["conclusion"])
            reader_packet.update(prior=request["prior"], question=request["question"])
        bridge = call("reader-bridge", SKILLS.parent / intake_version / "intake.md",
                      reader_packet, BRIDGE, 1040 if intake_version == "v5" else 820)
        accepted = {"findings": bridge["findings"]}
        if not accepted["findings"] and (
                not bridge["quote"].strip() or not any(bridge["quote"] in step["explanation"] for step in prose)):
            raise Stop("withheld", "The first-time-reader reviewer did not corroborate its claimed explanation.")
    findings = accepted["findings"]
    if ledger is not None and findings:
        findings = verify_intake_gaps(call, out, request, content, findings)
    if findings:
        state["findings"] = findings
        if any(f["kind"] == "capability" for f in findings):
            raise Stop("capability_unsupported", "An essential visual relationship is unsupported.")
        raise Stop("brief_repair_required", "Independent intake found a substantive gap.")
    return intake_version


def inspect_brief(args):
    from storygen import ROOT

    bundle = read(args.input)
    state = {"bundle_sha256": digest(bundle)}
    try:
        packet = evidence_packet(bundle)
        verify_snapshots(bundle["evidence"], args.input.parent / "retrieval")
        if bundle.get("workflow") == "semantic-web-v1":
            story_budget(args.input.parent, args.out, state["bundle_sha256"])
        reconsideration = args.input.parent / "reconsideration.json"
        if reconsideration.is_file():
            dispute = read(reconsideration)
            if dispute["bundle_sha256"] != state["bundle_sha256"]:
                raise ValueError("reconsideration does not bind to the candidate")
            packet["reconsideration"] = dispute
        model = args.models / read(ROOT / "models.json")[args.model]["file"]
        call = Calls(args.out, args.runtime, model, args.lease)
        if os.getenv("RESEARCHED_INTAKE_SKILL") == "v9":
            with model_server(args.runtime, model, args.lease, args.out / "model.log") as endpoint:
                call.endpoint = endpoint
                intake_version = brief_intake(call, packet, args.out, state)
        else:
            intake_version = brief_intake(call, packet, args.out, state)
        state.update(status="accepted", intake_skill=intake_version)
    except Stop as error:
        state.update(status=error.status, reason=error.reason)
    except (ValueError, KeyError, OSError, RuntimeError) as error:
        state.update(status="infrastructure_error", reason=str(error))
    save(args.out / "intake-outcome.json", state)
    print(json.dumps(state, ensure_ascii=False))


def produce(args, call, packet, bundle, out, state, ledger=None):
    from review_daily import inspect_media, visual_windows
    from storygen import render

    intake_version = brief_intake(call, packet, out, state, ledger)
    request, content = packet["request"], packet["content"]
    if not os.getenv("STORYGEN_VALIDATOR_PYTHON"):
        raise Stop("withheld", "Native renderer preflight is unavailable.")
    if request["delivery"]["language"].casefold() not in {"english", "en"} or request["delivery"]["account"] != "portrait-education":
        raise Stop("capability_unsupported", "This staging path supports the English portrait-education account.")
    author_packet = {"request": request, "content": content, "required_repairs": []}
    author = call
    if override := os.getenv("RESEARCHED_AUTHOR_RUNTIME"):
        author = Calls(out, Path(override), call.weights, call.lease)
        if not author.runtime.is_file():
            raise Stop("withheld", "The required local storyteller runtime is unavailable.")
    writer_version = os.getenv("RESEARCHED_WRITER_SKILL", "v1")
    schemas = {"v1": CANDIDATE, "v2": COMPACT_CANDIDATE, "v3": MARK_CANDIDATE,
               "v4": PLAN_CANDIDATE, "v5": NUMBERED_PLAN, "v6": NUMBERED_PLAN, "v7": NUMBERED_PLAN,
               "v8": INLINE_PLAN, "v9": INLINE_PLAN, "v10": INLINE_PLAN, "v11": INLINE_PLAN, "v12": INLINE_PLAN,
               "v13": VISUAL_SECTIONS, "v14": VISUAL_SECTIONS, "v15": DIRECTED_SECTIONS,
               "v16": DIRECTED_ARC, "v17": DIRECTED_ARC}
    if writer_version not in schemas:
        raise ValueError("unknown storyteller skill version")
    directed_arc = writer_version in {"v16", "v17"}
    directed_layout = writer_version in {"v15", "v16", "v17"}
    shape_bounds = directed_layout and os.getenv("RESEARCHED_SHAPE_BOUNDS") == "1"
    rule_cards = directed_layout and os.getenv("RESEARCHED_RULE_CARDS") == "1"
    if writer_version in {"v12", "v13", "v14"} or directed_layout:
        sources = index(bundle["evidence"]["sources"])
        passages = index(bundle["evidence"]["passages"])
        example_origins = set(content["example"]["origin"])
        author_packet["example_origins"] = [
            {"id": key, "publisher": sources[passages[key]["source_id"]]["publisher"]}
            for key in content["example"]["origin"] if key in passages
        ] + [{"id": item["id"], "status": item["status"]}
             for item in bundle["evidence"]["material"] if item["id"] in example_origins]
    feedback = []
    previous = None
    presentation = None
    presentation_revision = None
    layout_only = False
    previous_layout = None
    bind_example = os.getenv("RESEARCHED_BIND_NUMERIC_EXAMPLE") == "1"
    for revision in (1, 2, 3):
        if revision > 1:
            spend_repair(ledger, out, "storyboard", revision)
        try:
            writer_content = presentation_content(content) if writer_version == "v17" else content
            prompt = {**author_packet, "content": writer_content, "required_repairs": feedback}
            if previous is not None:
                prompt["previous_presentation"] = {"script": previous["script"],
                         "visual_sequence": [{k: v for k, v in beat.items() if k not in {"marks", "overlays", "rays"}}
                                             for beat in previous["beats"]]}
            narrative_version = {"v6": "v5", "v7": "v5", "v9": "v8", "v10": "v8", "v11": "v8",
                                 "v17": "v16"}.get(writer_version, writer_version)
            if layout_only:
                draft = presentation
            else:
                if writer_version == "v14":
                    narrative_version = "v13"
                draft = author(f"author-{revision:02d}", SKILLS.parent / narrative_version / "SKILL.md",
                               prompt, bound_story_schema(schemas[writer_version], content), 3400)
                presentation_revision = revision
            if writer_version not in {"v1", "v2", "v3"}:
                if not layout_only:
                    if schemas[writer_version] is INLINE_PLAN:
                        draft = inline_to_numbered(draft)
                    if directed_arc:
                        draft["sections"] = [draft.pop(key) for key in ("opening", "evidence", "payoff")]
                        draft = sections_to_numbered(draft)
                    if schemas[writer_version] in (VISUAL_SECTIONS, DIRECTED_SECTIONS):
                        draft = sections_to_numbered(draft)
                    if writer_version != "v4":
                        draft = number_plan(draft)
                    if bind_example:
                        check_spoken_case(content["example"], draft["script"])
                    presentation = draft
                previous = draft
                plans = index(draft["beats"])
                validate_cue_sequence(index(draft["script"]), plans)
                declared = {key for beat in plans.values() for key in beat["relationship_ids"]}
                missing = index(content["visible_relationships"]).keys() - declared
                if missing:
                    raise ValueError("presentation has no beat for approved relationships: " + ", ".join(sorted(missing)))
                layout_version = {"v8": "v7", "v10": "v9", "v11": "v9", "v12": "v9",
                                  "v13": "v9", "v14": "v9", "v16": "v15", "v17": "v15"}.get(writer_version, writer_version)
                panel_schema = {"v5": PANEL_LAYOUT, "v6": EXACT_LAYOUT, "v7": RESOLVED_LAYOUT, "v8": RESOLVED_LAYOUT,
                                "v9": BAND_LAYOUT, "v10": TYPED_BAND_LAYOUT, "v11": FITTED_BAND_LAYOUT,
                                 "v12": FITTED_BAND_LAYOUT, "v13": FITTED_BAND_LAYOUT, "v14": FITTED_BAND_LAYOUT}
                if directed_layout:
                    shapes = RULE_CARD if rule_cards else BOX_LAYOUT if shape_bounds else DIRECTED_LAYOUTS["shapes"]
                    layout_schema = obj(**{
                        key: shapes if beat["visual_kind"] == "shapes"
                        else DIRECTED_LAYOUTS[beat["visual_kind"]] for key, beat in plans.items()
                    })
                else:
                    layout_schema = LAYOUT if writer_version == "v4" else obj(**dict.fromkeys(plans, panel_schema[writer_version]))
                layout_skill = "layout-rule-card.md" if rule_cards else "layout-bounds.md" if shape_bounds else "layout.md"
                layout = author(f"author-layout-{revision:02d}", SKILLS.parent / layout_version / layout_skill,
                                {"presentation": draft, "approved_relationships": content["visible_relationships"],
                                 "approved_facts": content["facts"],
                                 "findings_to_resolve": feedback,
                                 **({"previous_layout": previous_layout} if layout_only else {})}, layout_schema, 3000)
                previous_layout = layout
                panels = ({row["id"]: {"shapes": row["shapes"], "rays": None} for row in layout["panels"]}
                          if writer_version == "v4" else layout)
                if panels.keys() != plans.keys():
                    raise ValueError("authored visual layouts do not match the model's beat IDs")
                if writer_version not in {"v4", "v5"}:
                    draft = compile_visual_sequence(
                        draft, panels, timed_arithmetic=os.getenv("RESEARCHED_TIME_ARITHMETIC_REVEAL") == "1",
                        framing_question=request["question"] if os.getenv("RESEARCHED_ANCHOR_RULE_CARDS") == "1" else None)
                else:
                    draft = {**draft, "beats": [{**beat, "rays": panels[beat["id"]]["rays"],
                             "overlays": [layout_overlay(shape) for shape in panels[beat["id"]]["shapes"]]}
                             for beat in draft["beats"]]}
            previous = draft
        except ValueError as error:
            feedback = [{"kind": "editorial", "location": "writer output",
                         "observation": str(error), "correction": "Return a complete compact storyboard."}]
            save(out / f"story-decision-{revision:02d}.json", {"status": "repair", "findings": feedback})
            continue
        feedback = []
        structurally_valid = True
        native_evidence = {}
        try:
            story = project(args, request, content, draft, native_evidence)
        except ValueError as error:
            structurally_valid = False
            feedback.append({"kind": "editorial", "location": "storyboard",
                             "observation": str(error), "correction": "Repair the authored geometry or cue."})
        else:
            save(out / f"native-diagram-evidence-{revision:02d}.json", native_evidence)
        editor_version = ("v1" if writer_version == "v1" else
                          "v3" if writer_version in {"v11", "v12", "v13", "v14"} or directed_layout else "v2")
        critique_skill = SKILLS.parent / editor_version / "critique.md"
        critique = call(f"story-critique-{revision:02d}", critique_skill,
                        {**author_packet, "draft": draft, "actual_preflight_evidence": native_evidence},
                        CRITIQUE, 1350)
        layout_only = ((writer_version == "v14" or directed_layout) and len(feedback) == 1
                       and feedback[0]["observation"].startswith("native renderer preflight:")
                       and not critique["findings"])
        feedback.extend(critique["findings"])
        save(out / f"story-decision-{revision:02d}.json", {"status": "repair" if feedback else "accepted",
                                                           "findings": feedback, "draft_sha256": digest(draft),
                                                           "repair_layout_only": layout_only})
        upstream_findings = [f for f in critique["findings"] if f["kind"] in {"missing_evidence", "missing_step"}]
        if upstream_findings and structurally_valid:
            confirmation = call(f"story-upstream-{revision:02d}", SKILLS.parent / "v3/intake.md",
                                {**packet, "possible_content_gaps": upstream_findings}, CRITIQUE, 1100)
        else:
            confirmation = {"findings": []}
        if any(f["kind"] in {"missing_evidence", "missing_step"} for f in confirmation["findings"]):
            state["findings"] = confirmation["findings"]
            raise Stop("brief_repair_required", "Authoring exposed a gap in the approved content.")
        if not feedback:
            break
    else:
        state["findings"] = feedback
        raise Stop("withheld", "Storyboard exhausted two bounded revisions.")
    lock = {"schema_version": "Storyboard/1", "bundle_sha256": digest(bundle),
            "native_diagram_evidence_sha256": digest(native_evidence),
            "intake_sha256": digest(read(out / "story-intake.json")),
            "reader_bridge_sha256": (digest(read(out / "reader-bridge.json"))
                                     if intake_version in {"v4", "v5"} else None),
            "author_sha256": digest(read(out / f"author-{presentation_revision:02d}.json")),
            "layout_author_sha256": (digest(read(out / f"author-layout-{revision:02d}.json"))
                                     if writer_version not in {"v1", "v2", "v3"} else None),
            "critique_sha256": digest(critique), "draft": draft,
            "render_payload_sha256": digest({k: v for k, v in story.items() if k != "storyboard_sha256"})}
    story["storyboard_sha256"] = digest(lock)
    save(out / "storyboard-lock.json", lock)
    save(out / "story.json", story)
    state["storyboard_revisions"] = revision - 1
    required_relationships = index(content["visible_relationships"])
    if writer_version in {"v12", "v13", "v14"} or directed_layout:
        check_schema = obj(requirements=seq(obj(id=ID, question=TEXT, fact_ids=IDS,
                   visual_relationship_ids=seq(choices(*required_relationships))), 1, 12))
        checks = call("derive-review", SKILLS.parent / "v12/derive.md", packet, check_schema, 1400)
        covered_visually = {key for check in checks["requirements"] for key in check["visual_relationship_ids"]}
        if required_relationships.keys() - covered_visually:
            raise ValueError("review checks do not require evidence for each essential visual relationship")
    else:
        checks = call("derive-review", SKILLS / "derive.md", packet, CHECKS, 1200)
    if any(set(row["fact_ids"]) - index(content["facts"]).keys() for row in checks["requirements"]):
        raise ValueError("review checks reference unsupported claims")
    result = render(args, story)
    state.update(renderer=result, render_submitted=True)
    if result["state"] != "succeeded":
        raise Stop("withheld", result.get("error", "Renderer did not produce a verified MP4."))
    state["mp4_sha256"] = result["download_sha256"]
    manifest = read(out / "manifest.json")
    if manifest.get("storyboard_sha256") != story["storyboard_sha256"]:
        raise ValueError("render manifest does not identify the approved storyboard")
    decoded, audio, _ = inspect_media(args, story, manifest)
    seen = visual_windows(args, story, manifest, decoded, include_previous=False, literal_diagrams=True)
    delivered = []
    for i, (cue, image) in enumerate(zip(decoded["cues"], seen, strict=True)):
        end = decoded["cues"][i+1]["seconds"] if i+1 < len(seen) else decoded["duration"]
        heard = "".join(w["word"] for w in audio if cue["seconds"] <= (w["start"]+w["end"])/2 < end)
        delivered.append({"beat_id": cue["id"], "seconds": cue["seconds"], "observed_pixels": image, "asr": heard,
                          "arithmetic": observed_arithmetic(image)})
    review = call("delivered-review", SKILLS.parent / "v2/media.md", {"requirements": checks["requirements"],
                   "objective": request["objective"], "delivered": delivered}, MEDIA_REVIEW, 1650)
    by_beat, required = {row["beat_id"]: row for row in delivered}, index(checks["requirements"])
    if any(f["beat_id"] not in by_beat or f["requirement_id"] not in required for f in review["findings"]):
        raise ValueError("whole-film verdict cites an unobserved beat or undefined requirement")
    if review["status"] == "draft_ready" and {f["requirement_id"] for f in review["findings"]} != required.keys():
        raise ValueError("whole-film review lacks affirmative findings for every requirement")
    conflicts = [{"beat_id": row["beat_id"], "seconds": row["seconds"], **check}
                 for row in delivered for check in row["arithmetic"] if not check["correct"]]
    repeated = repeated_rendered_panels(manifest, decoded)
    if conflicts or repeated:
        review["status"] = "withheld"
    verdict = {**review, "mp4_sha256": decoded["video_sha256"], "manifest_sha256": digest(manifest),
               "storyboard_sha256": digest(lock), "brief_sha256": digest(bundle["brief"]), "requirements": checks,
               "arithmetic_conflicts": conflicts,
               "repeated_rendered_panels": repeated,
               "timed_findings": [{**f, "seconds": by_beat[f["beat_id"]]["seconds"]} for f in review["findings"]]}
    if verdict["mp4_sha256"] != result["download_sha256"]:
        raise ValueError("review hash differs from the downloaded export")
    save(out / "local-verdict.json", verdict)
    state.update(status=review["status"], mp4_sha256=verdict["mp4_sha256"], verdict_sha256=digest(verdict),
                  delivery_authorized=False, findings=verdict["timed_findings"], arithmetic_conflicts=conflicts,
                  repeated_rendered_panels=repeated)
    if (ledger is not None and os.getenv("RESEARCHED_DELIVERED_BRIEF_RETURN") == "1"
            and review["status"] == "withheld" and not conflicts and not repeated):
        findings = verify_delivered_brief_gap(call, out, request, content, verdict, delivered)
        if findings:
            state["findings"] = findings
            raise Stop("brief_repair_required", "Delivered review confirmed a missing explanation in the brief.")


def run(args):
    from storygen import ROOT

    out = args.out
    incoming = request_input(args.input, args.topic_request)
    is_request = incoming["schema_version"] in {"TopicRequest/1", "TopicRequestText/1"}
    state = {"status": "withheld", "input_sha256": digest(incoming), "render_submitted": False,
             "delivery_authorized": False}
    final = out / "terminal-outcome.json"
    model = args.models / read(ROOT / "models.json")[args.model]["file"]
    brief_root = Path(briefgen.__file__).resolve().parent.parent
    configuration = {"input_sha256": state["input_sha256"], "model": args.model, "voice": args.voice,
                     "endpoint": args.video_url, "runtime": str(args.runtime.resolve()),
                     "model_file": str(model.resolve()),
                     "author_runtime": os.getenv("RESEARCHED_AUTHOR_RUNTIME"),
                     "intake_skill": os.getenv("RESEARCHED_INTAKE_SKILL", "v1"),
                     "writer_skill": os.getenv("RESEARCHED_WRITER_SKILL", "v1"),
                     "synthesis_skill": os.getenv("BRIEFGEN_SYNTHESIS_SKILL", "v1"),
                     "brief_review_skill": os.getenv("BRIEFGEN_REVIEW_SKILL"),
                     "passage_skill": os.getenv("BRIEFGEN_PASSAGE_SKILL", "v1"),
                     "broker_mode": "socket" if os.getenv("BRIEFGEN_BROKER_SOCKET") else "local",
                     "publishers_sha256": digest(os.getenv("DAILY_PUBLISHERS", "")),
                     "index_hosts_sha256": digest(os.getenv("BRIEFGEN_INDEX_HOSTS", ""))}
    repositories = {name: path for name, path in (("story", ROOT), ("brief", brief_root),
                    ("frames", args.frames_repo), ("video", args.video_repo)) if path is not None}
    configuration["commits"] = {
        name: subprocess.check_output(["git", "-C", path, "rev-parse", "HEAD"], text=True).strip()
        for name, path in repositories.items()
    }
    configuration["runtime_sha256"] = sha(args.runtime) if args.runtime.is_file() else None
    trial_flags = {name: os.environ[name] for name in (
        "BRIEFGEN_PROTECT_ASSIGNMENT_SCOPE", "BRIEFGEN_PRESERVE_PASSAGE_CONDITIONS",
        "BRIEFGEN_VERIFY_LITERAL_TRANSFER", "RESEARCHED_BIND_NUMERIC_EXAMPLE",
        "RESEARCHED_TIME_ARITHMETIC_REVEAL",
        "RESEARCHED_ANCHOR_RULE_CARDS",
    ) if name in os.environ}
    if trial_flags:
        configuration["trial_flags"] = trial_flags
    if native_publishers := os.getenv("BRIEFGEN_NATIVE_PUBLISHERS"):
        configuration["native_publishers_sha256"] = digest(native_publishers)
        configuration["openstax_books_sha256"] = digest(os.getenv("BRIEFGEN_OPENSTAX_BOOKS", ""))
        if os.getenv("BRIEFGEN_NATIVE_SAMPLE_ON_EMPTY") == "1":
            configuration["native_sample_on_empty"] = 4
    if os.getenv("RESEARCHED_RULE_CARDS") == "1":
        configuration["shapes_geometry"] = "spoken-rule-card-v2"
    elif os.getenv("RESEARCHED_SHAPE_BOUNDS") == "1":
        configuration["shapes_geometry"] = "bounding-box-v1"
    ledger = None
    web = not is_request and incoming.get("workflow") == "semantic-web-v1"
    if (web or os.getenv("RESEARCHED_SHARED_REPAIR_BUDGET") == "1" or "BRIEFGEN_REPAIR_LEDGER" in os.environ
            or "BRIEFGEN_REPAIR_LIMIT" in os.environ):
        from briefgen.repair_budget import repair_settings, ticket_history, verify_budget

        settings = story_budget(args.input.parent, out, state["input_sha256"]) if web else repair_settings(out)
        ledger = Path(settings["ledger"])
        configuration["repair_budget"] = "shared-content-v1"
        configuration["repair_limit"] = settings["limit"]
        configuration["repair_ledger"] = str(ledger)
        if os.getenv("RESEARCHED_DELIVERED_BRIEF_RETURN") == "1":
            configuration["delivered_brief_return"] = "v1"
    config_path = out / "workflow-config.json"
    if config_path.exists() and read(config_path) != configuration:
        raise ValueError("workflow configuration changed; use a new run directory")
    save(config_path, configuration)
    state["configuration_sha256"] = digest(configuration)

    def resume(path):
        saved = read(path)
        if (saved.get("input_sha256") != state["input_sha256"]
                or saved.get("configuration_sha256") != state["configuration_sha256"]):
            raise ValueError("request or workflow changed; use a new run directory")
        if ledger is not None:
            verify_budget(settings, saved)
        return saved

    if final.exists():
        resume(final)
        print(final.read_text(), end="")
        return
    environment = {**os.environ}
    if ledger is not None:
        environment["BRIEFGEN_REPAIR_LEDGER"] = str(ledger)
    if args.video_repo:
        os.environ["DAILY_VIDEO_REPO"] = str(args.video_repo.resolve())
    if args.frames_repo:
        os.environ["DAILY_FRAMES_REPO"] = str(args.frames_repo.resolve())
    first = out / "first-outcome.json"
    base = state.copy()
    for attempt in (1, 2):
        stage = out if attempt == 1 else out / "upstream-repair"
        if attempt == 1 and first.exists():
            state = resume(first)
        else:
            previous = state.get("findings", [])
            state = {**base, "attempt": attempt, "path": str(stage)}
            stage.mkdir(exist_ok=True)
            stage_args = Namespace(**{**vars(args), "out": stage})
            started = time.monotonic()
            try:
                if freeze := os.getenv("RESEARCHED_FREEZE"):
                    frozen = read(Path(freeze))
                    if set(repositories) != {"brief", "story", "frames", "video"}:
                        raise ValueError("a researched freeze requires the four repository checkouts")
                    if frozen["configuration"] != {k: v for k, v in configuration.items() if k != "input_sha256"}:
                        raise ValueError("execution settings differ from the researched freeze")
                    for path in repositories.values():
                        dirty = subprocess.check_output(["git", "--no-optional-locks", "-C", path,
                                                         "status", "--porcelain"], text=True)
                        if dirty:
                            raise ValueError(f"research freeze requires a clean checkout: {path}")
                    if not frozen["files"] or any(sha(Path(path)) != expected for path, expected in frozen["files"].items()):
                        raise ValueError("a pinned model, runtime or voice reference differs from the researched freeze")
                    state["freeze_sha256"] = digest(frozen)
                if is_request:
                    if not args.topic_request:
                        validate(REQUEST, incoming)
                    revisions = stage / "research"
                    command = [sys.executable, "-B", "-m", "briefgen", "prepare", str(args.input),
                               "--out", str(revisions), "--runtime", str(args.runtime),
                               "--weights", str(model), "--lease", str(args.lease)]
                    if args.topic_request:
                        command.append("--text")
                    snapshots = revisions / "retrieval"
                    if attempt > 1:
                        spend_repair(ledger, stage, "return-to-brief", attempt)
                        if ledger is None:
                            feedback = stage / "upstream-finding.json"
                            save(feedback, previous)
                            command.extend(["--feedback", str(feedback)])
                        else:
                            source = out / "research"
                            rejected = read(out / "input-bundle.json")
                            handoff = stage / "repair-handoff.json"
                            return_data = {"research_directory": str(source.resolve()),
                                           "bundle_sha256": digest(rejected), "findings": previous}
                            if (out / "delivered-owner-decision.json").is_file():
                                owner = read(out / "delivered-owner-decision.json")
                                if owner["disposition"] == "return_to_brief":
                                    return_data["delivered_owner"] = owner
                            save(handoff, return_data)
                            command.extend(["--repair-handoff", str(handoff)])
                            snapshots = source / "retrieval"
                    done = subprocess.run(command, env=environment, check=False, timeout=5400,
                                          capture_output=True, text=True)
                    if done.returncode:
                        (stage / "briefgen-error.log").write_text(done.stderr)
                        raise ValueError("Brief generator stopped unexpectedly; inspect briefgen-error.log.")
                    research = json.loads(done.stdout)
                    if research["status"] != "accepted":
                        raise Stop(research["status"], research["reason"])
                    bundle = read(revisions / "bundle.json")
                    if research["bundle_sha256"] != digest(bundle):
                        raise ValueError("content bundle changed after research acceptance")
                    verify_snapshots(bundle["evidence"], snapshots)
                else:
                    bundle = incoming
                packet = evidence_packet(bundle)
                if web:
                    verify_snapshots(bundle["evidence"], args.input.parent / "retrieval")
                save(stage / "input-bundle.json", bundle)
                produce(stage_args, Calls(stage, args.runtime, model, args.lease), packet, bundle, stage, state, ledger)
            except Stop as error:
                state.update(status=error.status, reason=error.reason)
            except TimeoutError:
                # A recorded renderer job remains resumable in this directory.
                if (stage / "submission.json").exists():
                    raise
                state.update(reason="A required local worker timed out.")
            except (ValueError, RuntimeError, OSError, KeyError, URLError, subprocess.SubprocessError) as error:
                state.update(reason=str(error), render_submitted=(stage / "submission.json").exists())
            state["attempt_wall_seconds"] = round(time.monotonic()-started, 3)
            if ledger is not None:
                state.update(repair_budget=settings, repair_history=ticket_history(settings))
            if attempt == 1:
                save(first, state)
        if state["status"] != "brief_repair_required" or not is_request:
            break
    save(final, state)
    print(final.read_text(), end="")
