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
Each stage checks the ordered tickets recorded by its predecessor. Further
repairs can extend the history. A changed or missing ticket blocks the job.
Supply a fresh reviewed approval when working from older saved briefs
whose receipts lack a budget. Resuming a completed topic verifies its
receipt and any accepted story without repeating the authoring calls.

## Experimental statement citations

This branch requires the companion Brief Generator with the statement
reader and shared ticket history (`2343e3d` or compatible).
With a `BriefBundle/2`, intake validates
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

## Experimental whole-packet support

`PacketEvidence/1` is a separate research handoff from Brief Generator
`47d5a5e` or compatible. Keep the trial directory, including its review
receipts, retrieval snapshots and original repair ledger. Keep the story
attempt records in their original job directory. Resume and audit verify
each ticket against its recorded stage, operation and revision, and
check the spending at acceptance. Reproduce older trials with their
original checkouts.

Only the renderer-free reader accepts this wrapper. It checks the final clearance
against the reviewed revision before authoring. The production commands,
saved approval planner and qualification benchmark refuse it.

The first intake check reads the entire reviewed lesson, including facts,
scope, definitions, calculations and visual descriptions. The second tests
the recovered answer on its own. Both see the learner's question, audience,
prior knowledge, objective, scope and requested takeaway. Neither receives
the bibliography, source excerpts, planner questions or caller notes.

When a story review alleges an omission in the brief, the existing gap
check uses the same lesson and task. Routing the issue back to narration
requires an exact quote within one teaching field. An absent, uncertain
or invalid result stops the job before another repair. A quote establishes
that the words occur; their relevance requires judgment. The saved call is
`verify-brief-gap-NN.json` and its assessment is `verify-brief-gap-NN-result.json`.

The `StoryCues/3` script has no per-utterance citation lists. The fact
review identifies each claim by utterance and verbatim words and also
checks the display title (`title` is reserved). It explains its basis
and can request a specific correction. It receives
the complete brief, original request with caller statuses, checked
calculations and retained quotations. The `source_id` of a web excerpt
identifies its publisher, page and retrieval date in `web_sources`.
The retrieval date records when the page was accessed. Draft links
serve as hints. Preserve explicit attribution when the caller asks for it.

Python limits numerals in the title, script and cue descriptions to
values in the lesson and its calculations. The fact and cue reviews
must check what those values measure, which case they belong to and
whether an assumed value is being presented as an observation. For
clearance, each numeral occurrence must appear in a unique, exact
claim or beat description quote. Quoting a number only establishes
coverage. The reviewer must judge its meaning. The
saved ledger and policy are checked again at audit. This trial carries
zero qualification credit. Keep live generation disabled pending
reviewer qualification and runtime compatibility.

Run the offline comparison with the companion checkout and tokenizer
library on `PYTHONPATH`:

```bash
python3 -B measure_packet_evidence.py --archive "$RECEIPTS" --source "$COHORT_ROOT" \
  --tokenizer "$TOKENIZER" --out "$RESULT"
```

This replays scripted briefs, uses lesson sections as sample utterances
and measures prompt sizes and deterministic checks. It makes no model
calls.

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

`review_saved_briefs.py` supports the legacy `EducationalQuality/1` route
with the active v3 manifest only. It requires a passing full reviewer gate,
the independent core repeats, both citation copy checks and a matching
validation receipt. Development studies carry zero qualification credit.
The runner reviews the saved briefs, keeps research frozen during repair,
reviews each revised candidate and requires intake before approving it.
After all 29 active topics pass, it uses the first two active IDs for
calibration, then continues to the complete benchmark and audit.
The integrated reviewer has a separate qualification process.

```bash
export PYTHONPATH=/path/to/brief-reviewer-v8:/path/to/story-qualification

python3 review_saved_briefs.py --cases /path/to/brief-reviewer-v8/benchmarks/reviewer-v8-cases-v3.json \
   --root /path/to/quality-30 --gate /path/to/passed-reviewer-gate \
   --validation /path/to/passed-validation/validation.json \
  --out /path/to/qualified-briefs --story-out /path/to/story-runs \
  --tandem-root /path/to/quality-30

# one bundle
python3 story_qualification.py qualify /path/to/bundle.json \
  --out /path/to/run/02 --topic 02

# all approved active bundles (35–75 s)
python3 story_qualification.py benchmark \
  --cases /path/to/qualified-briefs/approved.json \
  --root /path/to/qualified-briefs --out /path/to/story-runs/benchmark \
  --min-seconds 35 --max-seconds 75 --signature paper

# independent audit, after the benchmark
python3 story_qualification.py audit \
  --run /path/to/story-runs/benchmark --root /path/to/qualified-briefs \
  --out /path/to/story-runs/audit
```

`--only 02,03` limits a benchmark resume to named topics.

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
