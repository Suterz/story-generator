# Story qualification (renderer-free)

This stage turns an accepted brief into a reviewable spoken story and visible
beat plan. It stops before images, narration audio and video. It does not use
the renderer-coupled `produce()` path.

## Pipeline

1. **Intake** binds the brief's fact/citation ledger, verifies the retrieval
   snapshots and reconstructs the brief's answer with the v9
   `check-teaching` and `check-answer` calls.
2. **Narration** is authored in its own DeepSeek call. It must preserve the
   brief's reasoning and scope, cite only the facts it uses, and fit the
   declared duration window.
3. **Cues** are authored in a separate call from the approved visible
   relationships and the finished script.
4. **Independent reviews** audit facts/citations, prose/reasoning and cues in
   three separate calls. Python enforces exact quotations, citation subsets,
   sentence/beat/relationship coverage, valid responses, arithmetic, and
   duration.
5. Findings are routed to narration, cues or the brief. The brief route first
   checks whether the reasoning is already present; a genuinely missing
   premise stops the topic as an intake-reviewer error. Every repair produces
   a fresh version and a fresh set of reviews.
6. The brief and story share up to three content repairs per job. Set
   `BRIEFGEN_REPAIR_LIMIT` to 0–3 to lower the ceiling. The first story
   attempt is free. Each subsequent round spends one ticket. The story's
   `--repair-rounds` may further restrict the number of rewrites. An
   unresolved topic is withheld with its findings and responsible component.

A standalone job uses `repair-ledger.sqlite3` in its output directory.
Saved approvals carry their own ledger path and limit into story intake.
`BRIEFGEN_REPAIR_LEDGER` names an existing job's shared ledger. Keep the
same settings on resume. An explicit ledger applies to the whole invocation;
leave it unset for independent per-topic budgets in a cohort.

## Experimental statement citations

This branch requires the companion Brief Generator with the statement
reader (`24e70ce` or compatible). With a `BriefBundle/2`, intake validates
the source snapshots, brief revision and exact statement targets. The
answer reconstruction still reads the lesson alone. Narration and review
receive the whole brief, its original excerpts and the `claim_support`
table. For each utterance, `fact_ids` cites ordinary facts and
`claim_locations` cites statements that rely on additional sources.
Each additional citation applies only to its named statement.

The resulting `StoryCues/2` carries both sets of references. The audit
reconstructs the ledger and checks the final against the acceptance
receipt. A `BriefBundle/1` retains the ordinary `StoryCues/1` format.
The renderer and legacy repair path withhold v2 input. Live generation
requires independent qualification and a compatible runtime.

## Duration

The estimate uses the declared speaking rate (default 150 words per minute)
and authored pauses. Production requests may declare a window within 30–300
seconds using `delivery.min_seconds` and `delivery.max_seconds` or the CLI
overrides. The author chooses a length within the window that serves the
topic, audience and objective. The word range is guidance, and the cue limit
scales with the window. The frozen benchmark always uses 35–75 seconds.
Actual spoken duration is validated later, when audio exists.

## Visual signature

`signatures.json` holds the configurable visual signatures. The default
`paper` signature matches the established portrait paper look. Override it
with `--signature` or `--visual-signature`; it is recorded with every story.

## Commands

Run with the qualified briefgen checkout on `PYTHONPATH`:

For the frozen cohort, `review_saved_briefs.py` requires the complete passed
reviewer gate, including the independent core repeats. It re-reviews the saved
briefs, uses the brief-generator repair planner with research frozen, validates
and re-reviews repairs, and runs story intake before admitting each bundle.
With 30 approvals it proceeds to the story calibration, benchmark and audit.
The output root contains the original bundles, approvals and per-topic verdicts.

```bash
export PYTHONPATH=/path/to/brief-reviewer-v8:/path/to/story-qualification

python3 review_saved_briefs.py --cases /path/to/frozen-cases.json \
  --root /path/to/quality-30 --gate /path/to/passed-reviewer-gate \
  --out /path/to/qualified-briefs --story-out /path/to/story-runs \
  --tandem-root /path/to/quality-30

# one bundle
python3 story_qualification.py qualify /path/to/bundle.json \
  --out /path/to/run/01 --topic 01

# all 30 delivered bundles (35–75 s)
python3 story_qualification.py benchmark \
  --cases /tmp/opencode/reviewer-v8-cases.json \
  --root /path/to/quality-30 --out /path/to/story-runs/benchmark \
  --min-seconds 35 --max-seconds 75 --signature paper

# independent audit, after the benchmark
python3 story_qualification.py audit \
  --run /path/to/story-runs/benchmark --root /path/to/quality-30 \
  --out /path/to/story-runs/audit
```

`--only 01,02` limits a benchmark resume to named topics.

## Evidence

Each topic directory keeps:

- `configuration.json` — bundle, brief, pack, rate, duration, signature,
  skill hashes and model/runtime identity;
- `intake.json`, `narration-*.json`, `cues-*.json`;
- fact, prose and cue review receipts;
- `attempt-*.json` with the combined findings, call names and digests;
- `final.json` for an accepted story, or `draft.json` plus
  `terminal-outcome.json` for a withheld one.

The benchmark writes `summary.json` and `benchmark-report.md`. The audit writes
`audit.json` and `audit-report.md`, including a model verdict, objective
rechecks, and agreement with the pipeline verdict.

## Tests

`test_story_qualification.py` covers duration derivation, exact quotes,
numeric gating, citation binding, coverage, repair routing, bounded review
contract retries, and the audit's objective checks.
