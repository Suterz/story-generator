"""Re-review the frozen brief cohort after a passed reviewer gate."""
from argparse import ArgumentParser
import os
from pathlib import Path

from briefgen import semantic
from briefgen.contracts import check_brief, digest, read, save, verify_snapshots
from briefgen.educational_quality import ACTIVE_SHA, check_bundle, check_manifest, evaluation_policy, expected_decision
from briefgen.repair_budget import bind_budget, repair_limit, ticket_history, verify_budget
from briefgen.reviewer_v8 import review_bundle, reviewer_fingerprint
from briefgen.runtime import Calls
from story_qualification import Stop as IntakeStop
from story_qualification import (
    audit_command, benchmark_command, build_ledger, clone_call, intake, parser as story_parser,
)


def check_gate(directory, manifest, model):
    """Only the full active v3 legacy gate can drive the legacy planner."""
    check_manifest(manifest)
    if digest(manifest) != ACTIVE_SHA:
        raise ValueError("use the active reviewer-v8-cases-v3.json gate manifest")
    score = read(directory / "gate.json")
    config = read(directory / "config.json")
    policy = evaluation_policy("educational", manifest)
    labels = {f"{topic}-{kind}" for kind in ("accepted", "flawed") for topic in manifest[kind]}
    if (score["passed"] is not True or score["failures"] or score.get("qualification_credit") == 0
            or set(score["cases"]) != labels or config.get("cases_sha256") != ACTIVE_SHA
            or score.get("config_sha256") != digest(config)
            or score.get("evaluation_policy") != policy["schema_version"]
            or config.get("evaluation_policy_sha256") != digest(policy)
            or config["model"] != model or config.get("review_profile") != "educational"
            or config.get("reviewer_sha256") != reviewer_fingerprint("educational")):
        raise ValueError("saved briefs require a complete, matching reviewer gate")
    for label in labels:
        topic, kind = label.split("-")
        row = score["cases"][label]
        expected = expected_decision(policy, kind, topic)
        if (row.get("decision") != expected or row.get("expected") != expected or row.get("errors") != 0
                or kind == "flawed" and row.get("defect_named") is not True
                or topic in manifest["flawed"] and row.get("repeat_decision") != expected
                or expected == "repair" and not (row.get("repair_passed") and row.get("repeat_repair_passed"))):
            raise ValueError(f"{label}: missing or inconsistent full gate result")
    return score


def review_topic(out, call, directory, qualification, topic, *, profile):
    original = read(directory / "bundle.json")
    check_bundle(original)
    if (original.get("schema_version", "BriefBundle/1") != "BriefBundle/1"
            or "claim_citations" in original or "reviewed_bundle" in original):
        raise ValueError("the legacy repair planner requires a BriefBundle/1 approval")
    original_hash = digest(original)
    if original_hash != qualification["bundle_sha256"]:
        raise ValueError("the frozen brief changed after the gate")
    state = {"topic": topic, "original_sha256": original_hash, "model": call.identity,
             "review_profile": profile, "repair_budget": bind_budget(out),
             "qualification_sha256": digest(qualification)}
    terminal = out / "terminal.json"
    if terminal.exists():
        saved = read(terminal)
        verify_budget(state["repair_budget"], saved)
        if any(saved[key] != value for key, value in state.items()):
            raise ValueError("saved-brief receipt does not match this run")
        if saved["status"] == "accepted" and digest(read(out / "bundle.json")) != saved["bundle_sha256"]:
            raise ValueError("saved approval no longer matches the delivered artifact")
        return saved
    request, pack, brief = (original[key] for key in ("request", "evidence", "brief"))
    assignment = original["assignment"]
    save(out / "original.json", original)
    verify_snapshots(pack, directory / "retrieval")
    retrieval = out / "retrieval"
    if not retrieval.exists():
        retrieval.symlink_to((directory / "retrieval").resolve(), target_is_directory=True)
    if retrieval.resolve() != (directory / "retrieval").resolve():
        raise ValueError("repair must use the frozen retrieval directory")

    def check_candidate(run_out, run_call, packet, draft, label):
        if "reconsideration" in packet:
            raise semantic.Stop("reviewer_dispute", "The owner disputed the rejection; evidence is preserved.")
        record = review_bundle(run_out, run_call, request, assignment, pack, draft, label,
                               profile=profile)
        if record["skills"] != qualification["skills"]:
            raise ValueError("review skills differ from the passed gate")
        if label == "first":
            state["first_pass"] = record["decision"]
        if record["decision"] not in {"accept", "reject", "repair"}:
            raise semantic.Stop(record["decision"], f"Review {label} returned no content verdict.")
        return record["findings"]

    candidate = original
    try:
        check_brief(request, pack, brief, mechanical_only=True)
        findings = check_candidate(out, call, {}, brief, "first")
        if findings:
            candidate = semantic.run(out, call, request, assignment, findings, previous=original,
                                     candidate_reviewer=check_candidate, frozen_research=True)
        if candidate["evidence"] != pack or candidate["request"] != request:
            raise ValueError("repair changed the frozen evidence or request")
        ledger = build_ledger(candidate, out)
        if ledger["findings"]:
            raise ValueError("candidate failed deterministic intake")
        intake(call, out, ledger, state)
        save(out / "bundle.json", candidate)
        state.update(status="accepted", bundle_sha256=digest(candidate),
                     repaired=candidate["brief"]["content"] != brief["content"])
    except (semantic.Stop, IntakeStop) as error:
        state.update(status=error.status, reason=str(error))
    except (ValueError, RuntimeError) as error:
        state.update(status="pipeline_error", reason=str(error))
    state["repair_history"] = ticket_history(state["repair_budget"])
    verify_budget(state["repair_budget"], state)
    save(terminal, state)
    return state


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cases", required=True, type=Path,
                        help="Original saved-brief cohort to re-review and repair")
    parser.add_argument("--gate-cases", type=Path,
                        help="Manifest used by the passed gate (defaults to --cases)")
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--gate", required=True, type=Path)
    parser.add_argument("--validation", required=True, type=Path,
                        help="Unseen validation receipt for the passed gate")
    parser.add_argument("--out", required=True, type=Path)
    parser.add_argument("--story-out", required=True, type=Path)
    parser.add_argument("--tandem-root", required=True, type=Path)
    parser.add_argument("--lease", type=Path, default=Path.home() / "ai/storyboard-build/v2/gpu.lock")
    args = parser.parse_args()
    repair_limit()
    manifest = read(args.cases)
    gate_manifest = read(args.gate_cases) if args.gate_cases else manifest
    check_manifest({"accepted": manifest["accepted"], "flawed": manifest.get("flawed", {})})
    if set(manifest["accepted"]) != set(gate_manifest["accepted"]):
        parser.error("the saved topics must match the complete active gate")
    config = read(args.gate / "config.json")
    score = check_gate(args.gate, gate_manifest, config["model"])
    profile = config["review_profile"]
    os.environ.setdefault("BRIEFGEN_TANDEM_CONTEXT", "12288")
    args.out.mkdir(parents=True, exist_ok=True)
    results = {}
    with Calls.for_tandem(args.out, args.tandem_root, args.lease).tandem(args.tandem_root) as call:
        if config["model"] != call.identity:
            raise ValueError("the saved-brief model differs from the reviewer gate")
        validation = read(args.validation)
        if (validation["passed"] is not True or validation["gate_sha256"] != digest(score)
                or validation.get("evaluation_policy") != score["evaluation_policy"]
                or validation.get("qualification_credit") == 0
                or not validation["cases"] or len(validation["cases"]) != validation["commitment"]["count"]
                or any(row["match"] is not True or row["expected"] != row["actual"]
                       for row in validation["cases"].values())):
            raise ValueError("saved briefs require passing unseen validation for this gate")
        save(args.out / "gate-receipt.json", score)
        save(args.out / "validation-receipt.json", validation)
        for topic, relative in sorted(manifest["accepted"].items()):
            directory = args.out / topic
            directory.mkdir(exist_ok=True)
            qualification = read(args.gate / f"review-v8-{topic}-accepted.json")
            gate_relative = gate_manifest["accepted"][topic]
            if relative != gate_relative:
                repaired = args.root / gate_relative
                repair = read(repaired.with_name(f"{repaired.name}-repair.json"))
                if (repair.get("schema_version") != "BenchmarkRepair/1"
                        or repair["source"] != relative or repair["destination"] != gate_relative
                        or repair["repaired_bundle_sha256"] != qualification["bundle_sha256"]):
                    raise ValueError(f"{topic}: missing matching benchmark repair provenance")
                qualification = {**qualification, "gate_bundle_sha256": qualification["bundle_sha256"],
                                 "bundle_sha256": repair["original_bundle_sha256"]}
            results[topic] = review_topic(directory, clone_call(call, directory),
                                          args.root / relative, qualification, topic, profile=profile)
            state = results[topic]
            print(f"{topic}: first={state.get('first_pass', 'unavailable')} final={state['status']}", flush=True)
            save(args.out / "summary.json", results)
    approved = {topic: topic for topic, state in results.items() if state["status"] == "accepted"}
    approved_manifest = args.out / "approved.json"
    save(approved_manifest, {"accepted": approved})
    missing = gate_manifest["accepted"].keys() - approved.keys()
    if missing:
        raise SystemExit(f"Stage 1 withheld {len(missing)} briefs; see summary.json")

    common = ["--root", str(args.out), "--tandem-root", str(args.tandem_root), "--lease", str(args.lease)]
    benchmark = ["benchmark", "--cases", str(approved_manifest),
                 "--out", str(args.story_out / "benchmark"), *common]
    calibration = sorted(approved)[:2]
    benchmark_command(story_parser().parse_args([*benchmark, "--only", ",".join(calibration)]))
    smoke = read(args.story_out / "benchmark/summary.json")
    if set(smoke) != set(calibration) or any(row["status"] != "accepted" for row in smoke.values()):
        raise SystemExit("Story calibration did not pass; see benchmark/summary.json")
    benchmark_command(story_parser().parse_args(benchmark))
    audit_command(story_parser().parse_args([
        "audit", "--run", str(args.story_out / "benchmark"), "--out", str(args.story_out / "audit"), *common,
    ]))


if __name__ == "__main__":
    main()
