# Researched video staging

## 2026-12-26 — Check the accepted story against the reviewed attempt

At 09:00:52 UTC a scripted `StoryCues/3` resume accepted changes to the
unit, title, beat description, recovered answer and review digest when the
final and its terminal digest agreed with each other. The accepted attempt
still identified the original narration and cues. Use those saved outputs,
the configuration and intake to reconstruct the final for resume and audit.
This also covers cue-only repairs, which can reuse earlier narration.

All five changed finals now fail even with a matching terminal digest.
A changed saved narration fails against its attempt digest. The valid
cue-only repair resumes and passes audit. All 147 tests passed. This checks
artifact fidelity; factual judgments still depend on the reviewers.

## 2026-12-26 — Recover the answer from every part of the lesson

At 08:36 UTC `ec08691` sent identical intake and disputed-gap requests
before and after six corrections: historical 7 and 25, transfer 3, 18,
22 and 26. One changed `30 * 2` to `30 * 3`; another reversed an inverted
definition. The projections omitted those fields. The gap check also
certified “2 mm”, “12 m” and “12 Mm” against “12 mm”. At 08:38:52 a
scripted run through `Calls` showed its gap summary had overwritten all
64 call receipts in each condition.

Prediction: the intact lesson and the caller's teaching goal will make
all changes distinguishable. The source record must remain separate for
these checks, so a model cannot extract a missing answer from it. Keep the
independent completeness check limited to the task and recovered answer.
For a disputed omission, withhold on uncertainty, repeated indices or
inexact quotes. Save the call and derived result separately in both readers.

With Brief Generator `ca12c25`, all 24 edited pairs now differ at both
checks. Holding the recovered answer fixed gives 24 identical completeness
requests. A change in the objective reaches all three; an extra source
lead reaches none. The partial quantity and unit quotes now fail, and
an unresolved objection consumes no additional repair. All 128 gap call
receipts survived. All 896 author and review prompts and their deterministic
results reproduced. The public scripted box-plot story again used one ticket,
ran 41.7 estimated seconds, resumed without calls, passed audit and rejected
an altered credit. Tests: 147 story.

| Q8 prompt sizing on the same 64 scripted copies | Bound | Packet |
|---|---:|---:|
| Two intake calls per lesson | 63,697 | 99,486 |
| Intake, both authors and three reviews | 1,056,804 | 1,078,963 |
| Also one repair request per author | 1,456,225 | 1,471,556 |
| Separate simulation of one disputed gap per lesson | 52,537 | 90,079 |

Keep the full lesson. The 35,789 extra intake tokens outweigh the
20,458 saved on the seven other requests. The reader comparison now also
varies teaching visibility. Including 65 brief jobs and both simulated
author repairs gives 1,795,051 → 1,733,462 input tokens (−3.43%). No
assumption about actual repair frequency, semantic success or elapsed time.

See `reports-1214/integrated-packet-story-intake-before-v1.json`
(`a10de7ca…436cd218`), `integrated-packet-story-intake-after-v1.json`
(`e1372f3a…2417b7fa`), `integrated-packet-web-story-v2.json`
(`e406ba7f…ea0d5bc2`) and the cases of `integrated-packet-story-v4.json`
(`846182cf…21b95dfa`). No inference, media or qualification credit.

## 2026-12-26 — Check the acquisition date on the public story path

At 08:20 UTC `q8_integrated_web_story.py` used the historical box-plot
brief with Brief Generator `47d5a5e` and Story Generator `0443f62`.
Prediction: neither a page address nor a date of access should permit
a novel measurement. Across 33 briefs the reader blocked 22 URL values
and 99 date values absent from the reviewed lesson, counted once per
field and brief. Four overlaps remained eligible through the lesson:
4, 4.0 and two instances of 12. Their use still needs semantic review.

`story_qualification qualify` sent “2026 individual observations” back
for correction. The year was in the retrieval dates alone. The author
received the objection, used one shared ticket and returned a 103-word
script (estimated 41.7 s). Both web records and the two quotations
reached narration, cue authoring, the three reviews and a separate
`audit`. Resume made no additional calls. Altering the NIST credit to
CDC after acceptance stopped resume before runtime selection.

See `reports-1214/integrated-packet-web-story-v1.json` (`e54be8ea…cdfb9c5c`).
All answers were scripted. No inference, media or qualification credit.

## 2026-12-26 — Show the saved web record to the author and reviewers

At 08:11:22 UTC the story ledger distinguished two saved field-log
addresses and two retrieval dates. Neither difference reached narration
or factual review. The two publisher labels were distinguishable. In
each pair the lesson, source ID and original quotation were identical;
the answer to a specific attribution question changed.

Prediction: sharing the brief reviewer's directory by source ID makes
each answer checkable while preserving numeral permissions and the
native readers. Use Brief Generator `47d5a5e`. While constructing the
controls, reusing the caller's object also changed the first ledger's
source records and left its passage labels stale. Keep a separate copy
of the verified packet for that ledger.

All three differences now reach both reviewers and the source key in
both brief presentations. The 231 web prompts in the seven-stage sizing
test received the same source details. Every script, numerical check,
scripted decision and repair, and every legacy prompt reproduced. The
448 packet prompts cost 1,372,070 tokens (+27,331, still 1.47% below
the bound trial). Largest: 7,796. Minimum spare: 784 at 12,288 with
stage limits or 2,980 under the research profile. A scripted blanket
clearance still accepts all three false credits. Correct semantic
decisions and live runtime compatibility remain open.

`reports-1214/integrated-packet-story-v4.json` (`a582fcc0…8d2bb639`)
and `integrated-packet-directory-after-v2.json` (`b061b695…8eb19fe2`).
143 story tests, 450 brief tests. No model call or qualification credit.

## 2026-12-26 — Check which operation spent each packet repair

At 07:40:37 UTC `5a57869` resumed a two-attempt accepted story after
deleting the story ticket, borrowing the brief ticket, renumbering the
attempt or shortening both ticket lists. The range check allowed all
four. The story had used the second and last ticket to remove a card
number from a rainfall observation.

Prediction: checking the operation, directory and attempt against the
ledger and recording the spending at the accepted attempt will let a
later stage extend the history while detecting lost charges. Use Brief
Generator `9ddd165` for the reservation and operation checks. Keep the
legacy reader's interface. Semantic inputs and `StoryCues/3` are unchanged.

All four changes now stop resume, as does changing both histories and
relabeling the second attempt as the first. The public scripted
qualification path still spends one brief and one story ticket, resumes
without a call and passes a separate scripted audit. Damaged trial tickets
stop before model selection. An altered history in the saved decision
blocks audit. A failed authoring call and its one transport retry on the
second attempt still spend just the one story ticket; resume preserves
the failure and makes no call.

All 65 cases of `integrated-packet-story-v3.json` reproduced, including
896 prompts across both policies and the original negative controls.
Case digest `e53166ec…466ad2d0`. Tests: 142 story and 434 brief.
No live story generation or qualification credit.

## 2026-12-26 — Check which quantities the reviewer actually quotes

At 07:26:54 UTC `c218e3b` cleared an utterance changing 12 mm of rain to
12 m with a scripted review quoting just “At noon”. None of the three
story reviewers saw the changed title. At 07:28:54 the reader also
accepted both “2 mm” and “12 m” as quotes from “12 mm”. At 07:30:37 the
cue reader accepted “12 Mm” as an exact match for the visible label.

First try comparing otherwise identical clauses with numbers masked.
Like [HERMAN §3.1](https://aclanthology.org/2020.findings-emnlp.203.pdf),
use competing numbers from the same input. Judge the changes individually.
The rule would recover all three lost objections. In 28 labelled lines
it would catch 8/14 wrong claims and reject 2/14 sound ones. Substituting
2400 for 2000 preserves the leap-year verdict. Reversing the order of
summands preserves the wind-speed calculation. A paraphrase swapping
the two lamps' times escaped. Discard the rule. See the local offline
probe `q8_integrated_numeric.py` and `integrated-packet-numeric-v1.json`
(`ce09f5e0…04f92fd3`) in the review archive.

Instead use the existing reviewers. Prediction: a clearance can require
the actual title and each numeral occurrence in an exact quote without
asking authors for source links or adding a model call. Use the companion
quote resolver and check the original substring, including case. Keep
each objection actionable even when its quote omits a different quantity.
Remove empty legacy fact lists from packet repair requests.

* All 64 scripts and their illustrative beats passed the complete quote
  test, covering 355 numerals in 387 title and script lines and 23 in 323
  beat descriptions. Using an exact but unrelated word on each numerical
  line blocked 106/106 fact and 5/5 cue clearances.
* The 12/21 mm swaps still failed the vocabulary check. For the other six
  errors, a scripted objection reached the narration repair with the
  original quote, location, reason and context. A blanket scripted
  clearance still passed all six. Detection of a wrong role, missing
  premise or false attribution depends on semantic judgment. No live
  story quality result. With a wrong unit in both title and narration,
  the actual author request contained both objections. One story ticket
  covered the revision, followed by three fresh scripted reviews.
* 448 prompts: 1,344,739 tokens, up 4,056 from the first packet comparison
  with the legacy reader fixed, down 47,789 (3.43%) from the bound
  comparison. Largest prompt 7,678; minimum spare 3,098 with the Q8 reserve,
  902 with stage limits at 12,288. The 448 bound prompts, 59 earlier
  views, 231 prompts and 413 excluded source numerals all reproduced.

See `reports-1214/integrated-packet-story-v3.json` (`8eacb20d…58f9d57d`).
140 local tests passed. These scripted checks carry zero gate credit.

## 2026-12-26 — Whole-packet story handoff, scripted comparison

At 07:04:37 UTC `86f2a60` had the signed 12 mm observation in its
fact-review input. Even citing every fact left the actual measurement
ineligible. At 07:10:23 the experimental brief wrapper first failed
on `request`, and the production budget reader expected a web approval.
Test whether allowing the numbers in the reviewed lesson preserves
access without treating every number in the bibliography as eligible.

Use the separate `PacketEvidence/1` trial from Brief Generator `56fc382`.
Check its clearance and budget, preserve complete passages, locations,
caller roles and derivations, and save `StoryCues/3`. Keep the answer
reconstruction limited to the teaching text. The fact reviewer reports
the exact words, basis and verdict on each spoken claim. The author and
reviewers no longer need to attach references. V1 and v2 keep their
own schemas, skills, numeral boundaries and permissions. `storygen.py
run`, `brief-intake`, the legacy planner and the benchmark refuse trials.

`measure_packet_evidence.py` replayed the two support policies with equal
teaching corrections and the same section text, illustrative beats and
one repair request per author. The illegible reading withheld. All 64
other inputs retained the same 179 passages and 33 calculations. Across
448 requests per policy, prompt tokens fell from 1,392,528 to 1,340,683
(3.7%); spoken fact reviews fell from 205,363 to 181,552. The longest
packet prompt was 7,656 tokens. Smallest spare: 3,120 with the research
reserve, 897 at 12,288 with stage-specific limits. One script fit the
35–75 second window. No inference or evidence of narration quality.

* 27 numerical objections on 18 scripts fell to zero. All 413 distinct
  per-lesson numerals found only in the sources failed insertion tests.
  Compact units, signs, decimal fractions and exponents have specific
  controls. The title and cue descriptions use the same check.
* **Lost protection:** of eight altered lines, both checks rejected the
  incorrect 12/21 mm substitutions. The old check with section-level
  references also caught 51 cards after replacement, 500°C for the
  typical biscuit firing and a duration of 16 seconds borrowed from the
  transfer's area. Giving the old author every fact lost all three checks.
  Both allowed an exchanged lamp duration, an assumed load presented
  as observed and a false attribution. A number's presence establishes
  neither its role nor its relevance. Test semantic discrimination before
  adopting this policy.
* At 07:15:56 two wrong claims in a single line yielded one repair,
  and at 07:21:33 a quote could change mm to Mm. Matching objections
  by verdict and exact quote now preserves both; the case change fails.
  At 07:19:13 removing a spent ledger during narration restarted the
  count. Recheck the spend before another repair and before acceptance.
  The scripted public path spent one brief and one story ticket under
  a limit of two, resumed without another call and passed a separate
  scripted audit. Altered policy, source records, flags, intake evidence
  or ticket history blocked acceptance or resume.

The earlier 59 views and 231 prompts reproduced their stored records.
137 story tests and 429 companion tests passed locally. See `reports-1214`
`integrated-packet-story-probe-v1.json` (`79cfc44e…5d22716a`) and
`integrated-packet-story-v2.json` (`8fed03d3…24342ae6`). The preliminary
v1 sizing shared the new numeral parser across both readers. V2 restores
legacy boundaries and includes the altered lines. No media or gate credit.

## 2026-12-26 — Preserve caller status and full quotations in story review

At 00:32:44 UTC `8f1ac84` sent identical fact reviews for a recorded
30 cm measurement and a hypothetical 30 cm measurement. Both appeared
as “approved material”. Neither saved story ledger included the item.
At 00:37:09 the two scripted web jobs had different bundle identities
but identical spoken fact packets and v9 fact checks. In the 33 original
briefs all 111 passage previews were cut short; 22 complete quotations
were unavailable even after checking the repeated fact attachments.

Test whether one representation per source preserves this distinction.
Use Brief Generator `2cafbbd` for ID uniqueness and input validation.
Show the whole request, brief and passage index at narration, cues,
their reviews and audit. Preserve the equation display in fact review.
Keep the ordinary fact IDs, individual statement references and approved
or hypothetical givens in the saved ledger. V9 now supplies the original
caller record and any operand used only by a cited calculation. Keep the
separate teaching check limited to recovering the lesson's own answer.

* The paired fact packets now differ only in the status. With fixed
  replies `prepare --web`, `qualify` and `storygen.py brief-intake` v9
  carried that status through three jobs, including one with competing
  caller IDs. All three resumed without another model call or repair.
  Omitting, reversing or changing the status to a lead failed all nine
  story resumes even with a matching outer digest. An intake objection
  returned the precise fact for repair. Lead and uncertain operands
  failed before the v9 model opened.
* Across those 33 historical originals and 26 transfer inputs, 169/169
  excerpts were complete, 33 calculations retained, and all fact
  permissions unchanged. Only three eligible caller ledgers changed.
  Spoken fact prompts fell from 196,339 to 194,764 Q8 tokens in total
  (historical −9,240; transfer +7,665).
* For the 33 prospective controls including nine statement references,
  231/231 author, review and repair packets contained the full context,
  up from 35. Removing duplicate visible relationships saved 5,949
  tokens. Keep the complete view despite a total increase from 717,796
  to 1,009,409 (+40.6%). The longest prompt was 7,748. The smallest
  remaining margin was 3,028 tokens with the Q8 research reserve or
  590 with a 12,288 context and the story stage's output allowance.
  This uses section text as narration, placeholder beats and one repair
  per author. Only one script fit the 35–75 second window. These are
  sizing fixtures, with no evidence yet about spoken quality or duration.

Receipts: `reports-1214/integrated-material-v1/`, `validation.json`
(`4849b48a…a75e8b9b`), `role-cli.json` (`85fb51af…e5848395`),
`size-before.json` and `size-final.json` (`5765b9a4…7015d673`).
The preliminary `after.json` probe mutated its own saved-status field
during the tamper test. `inspection.json` isolates that copy and compares
it with the file on disk. All other fields matched. Final scripted
records: `7a3d2808…51450855`. Tests: 127. No inference, rendering,
delivery or qualification credit.

## 2026-12-26 — Keep a rounded estimate distinct from an equality

At 00:18:24 UTC, `4ea84cb` put `10^(1.44*2) = ≈758.6` in the origin,
the fact review and the text used to verify an objection. All three
rendered the calculation independently. Use the verified relation from
Brief Generator `870d529` once and reuse that text. Leave the structured
operands, expression and result intact.

All 21 calculations in the 33 active originals reached all three views.
Only the approximation changed. Using disposable inputs and fixed replies,
`qualify` reached the fact review with `10^(1.44*2) ≈ 758.6` and the
calendar's `365 + 1/4 - 1/100 + 1/400 = 365.2425`. Removing the exponent
parentheses blocked the input before intake. The CLI reports an invalid
import as `infrastructure_error`; the error names the calculation. The
review was deliberately stopped at the packet. No inference, rendering
or qualification. Tests: 124 passed. See `integrated-arithmetic-v1/`
in the review archive, `story.json` (`d4d2e869…1e61b63a`) and
`story-cli.json` (`86fbd539…7fb9303b`).

## 2026-12-25 — Continue an intake return on the original ledger

At 23:00 UTC `ebfda34` refused a valid returned approval whose repair
ledger lived in its parent stage. It also accepted a different ticket in
a replacement database at the expected path. The story reader derived
the path from the current directory and checked only for a file.

Use Brief Generator `2343e3d` to read the saved setting and verify the
ticket history at approval, story intake and resume. A scripted public
web job reviewed a rain-gauge brief, handled a return, spent one ticket
and reviewed its revision. All three entry points (`qualify`, `run`,
`brief-intake`) reached deliberately unavailable models with the inherited
ledger. All three refused the substituted ticket. On a copy of topic 08,
removing a subsequent spend blocked `run` resume and preserved the first
receipt. Completed story qualification now rechecks the saved result
without authoring again. A changed final or missing story ticket blocks
resume. Tests: 123 passed. No live inference, rendering or gate credit.

## 2026-12-25 — Require the active historical manifest

The saved-brief runner counted 35 labels, demanded 30 approvals and
started calibration with a retired topic. The active companion gate at
`24e70ce` specifies 29 positive controls and four challenges. A simulated
33-label record failed the obsolete size check. Bind the legacy planner
to the active manifest and `EducationalQuality/1`, checking each expected
decision, eight independent repeats and both citation repairs before
selecting a model. Calibration takes the first two active IDs.

In disposable directories the CLI rejected a zero-credit record and a
missing control. A complete fixture reached a deliberately absent model.
Tests also rejected a missing repeat, wrong verdict, changed model and
failed repeat repair. Both the real validation input and the story model
remained unused. 122 tests passed. This change supplies no gate result.

## 2026-12-25 — Share the job's repair limit

Hypothesis: restarting the count at story intake allows extra rewrites.
On a short rain-gauge fixture with its one ticket already spent on the
brief, `8891993` called the narrator four times. The saved cohort
runner also changed a limit of one to three and removed the supplied
ledger path before model selection.

Carry the shared path and limit with the saved approval. Charge each
new story revision before rewriting. The same fixture now stops after
the initial narration. With two prior tickets and a ceiling of three,
the story used ticket three, reused it on replay, and could not proceed
to a further revision. Changed paths and a missing spent ledger blocked
the handoff. Standalone limits of 0, 1 and 3 allowed 1, 2 and 4 total
drafts. `qualify` rejected −1 and 4 before runtime selection. The saved
runner and `storygen.py run` retained the configured limit and path.
121 tests passed. These were offline calls with fixed replies or a
deliberately unavailable runtime.

## 2026-12-25 — Statement citations at the brief boundary

At `06e5af9`, removing all nine local links or staling their target
hashes in five unsealed controls left both the intake evidence packet
and spoken review packet identical. Only the bundle hash changed in
the ledger. A synthetic rain gauge reproduced the loss: `brief-intake`
reached the deliberately unavailable runtime with a stale citation.

With Brief Generator `24e70ce`, bind the exact target in `BriefBundle/2`
and permit references to it separately from facts. All 33 prospective
controls reconstructed. The nine links reached the narration and review
packets and the projected ledger with the original fact permissions.
All nine stale copies failed. Using a one-sentence placeholder script
and the 1214 tokenizer, the five fact prompts took 3,380–6,851 tokens,
and narration 3,036–6,509. Measure full requests before live use.

Two counterexamples required tighter checks. A fact related to an
example could supply its locally sourced 12 mm even without the example
citation. An accepted spoken review could ignore an utterance's only
statement citation. The example and transfer now expose their ordinary
sentences to the existing numeric check; the linked sentences need their
own references. An acceptance must account for each cited statement.

A full scripted round then failed with `KeyError: 'beats'`. Reproduced
on `06e5af9` with ordinary fact references: the caller reversed the
script and cues. Naming both arguments fixed the call. The round now
writes `StoryCues/2`; audit rejects a changed utterance or ledger. The
legacy `storygen.py brief-intake` and `run` commands stop with
`unsupported_brief_version` for both valid and stale v2 inputs. A v1
control still reaches runtime selection. Tests: 118 passed. Zero model
or rendering calls. Live use awaits the reviewer gate and compatible
runtime; these checks confer no qualification credit.

## 2026-12-06 — Run the handoff from the gate receipts

The cohort runner binds the passed 35-bundle gate to the active tandem
configuration and each frozen bundle. It reuses Brief Generator's patch
loop with research disabled, sends every revised candidate through the
qualified reviewer, and passes only reviewed candidates to intake.
Once the 30 approvals are recorded, it starts story calibration,
benchmark and audit using the established 35–75 second cohort window.
The route is exercised offline; live qualification still needs the gate.

## 2026-12-06 — Estimate duration from the requested window and speaking rate

A midpoint target encouraged padding simple stories and compressing dense
ones. The renderer-free author and repair calls now choose length from the
topic, audience, objective and requested window. Offline checks at 150 wpm
accept the 30- and 300-second estimates and reject a pause pushing the latter
over budget. The benchmark CLI enforces 35–75 seconds. Live duration
qualification remains pending the brief-reviewer gate.

## 2026-12-01 — Separate evidence fidelity from teaching sufficiency

The v8 rejection of the intact calendar brief requested repeated facts
in the conclusion. The matched split probe checked each fact against
its own citations, reconstructed the topic answer without external
evidence, and checked that answer for completeness. It accepted the
sound reasoning, detected the missing condition, and marked reversed
wind direction contradicted. v9 exercises those packets in real intake.

## 2026-12-01 — Audit claims individually at intake

v7 accepted the reversed wind-direction control despite the false fact
and its contradictory source. The staged v8 response requires a
source check for every fact and literal witnesses for the reasoning in
an accepted brief. Re-run the same negative and the matched calendar
controls before treating a v8 receipt as qualification evidence.

## 2026-12-01 — One outcome per independent intake

On the intact calendar control, v6 marked the correct answer accept and
then returned optional requests to repeat its reasoning. v7 tests a
single accept-or-return record; the model can cite reasoning across
fields, and a return must locate a material defect.

## 2026-12-01 — Independently review exact semantic web briefs

The staged `brief-intake` command uses Mistral, sees full source spans
and derivations for semantic web briefs, and checks the exact bundle
hash when a brief owner disputes an objection. It does not render or
rewrite a brief. The staged launcher owns returning a rejection.

## 2026-11-30 — Wrap complete ruled-card sentences for portrait rendering

Anchoring the full caller question exposed a native one-line width limit. Wrap the same complete sentence into closely grouped support lines, keeping the pronunciation, middle cards and result cue fixed. The exact previously rejected layout passed native composition with this projection.

## 2026-11-30 — Keep complete opening and payoff thoughts on rule cards

The timed-equation video corrected the early numerical reveal, with bit-identical decoded audio and identical opening and payoff frames. Those unchanged frames still used fragmented prose and exposed the rule in the opening. The optional card compiler now takes the actual request question for the opening and complete sentences of the authored answer for the payoff; the measured middle sequence remains unchanged.

## 2026-11-30 — Reveal the worked result at the matching spoken cue

The ordinary calendar export passed machine review but displayed 5.25 at 13.27 seconds, before the audible result at 26.34 seconds. The optional worked-division card now starts with only the operands and adds its complete result at the unique spoken equals phrase. The underlying narration does not change. Exact delivery still needs editorial review; the old machine verdict remains preserved.

## 2026-11-30 — Compile the worked equation instead of shortening it

A calendar narration correctly worked 2100 divided by 400, but the free short-line layout omitted the decisive denominator. The opt-in rule-card compiler reuses and verifies the narrated division as one centered line, plus its whole-number decision. The same-speech replay passed real native preflight. Generated opening and payoff labels remain subject to media quality review.

## 2026-11-30 — Preserve worked-case numbers in narration

The calendar repair produced a source-supported brief and a valid changed case, but the author narrated only the general rule. In opt-in staging, explicit numeric inputs in the approved worked scenario must appear in the drafted speech before layout can begin. Qualitative scenarios remain unaffected. This measures number retention; later review must still check the worked reasoning.

## 2026-11-30 — Derive an unambiguous cue without rewriting speech

The public wind-barb run exposed a compiler-derived three-word prefix that appeared twice at its authored cue. Extend the prefix only until it is unique in that sentence. The archived narration is unchanged; the separate content repair addresses the inaccurate calm-wind example.

## 2026-11-30 — Attach a delivered rejection to its proposed brief repair

A withheld export can propose a targeted brief fix only when a timed observation binds to that exact MP4 and a separate review confirms that the explanation is missing in the accepted brief. The original export and verdict remain in the first attempt. Unit controls cover unsupported quotes and uncertain confirmation; end-to-end positive delivery repair is still an open gate.

## 2026-11-30 — Test bounded sampling and an unambiguous shape contract

The paper-bridge layout used apparent corners in an ambiguous points array that the compositor interpreted as center and extent. A separate closed bounds contract names left, top, right and bottom explicitly. The discovery sampler and shape contract are separate opt-ins and preserved in stage configuration.

## 2026-11-30 — Test publisher-native discovery on unchanged requests

The frozen baseline had no useful document for the paper bridge, ShareAlike, or wind barb. Adding domains to sitemap search instead returned unrelated textbook hits. Live publisher-wide catalogues and the Creative Commons search API expose relevant leads in a small receipt probe. The optional provider uses the existing document broker; leads do not count as sourced facts. The scored baseline is unchanged.

## 2026-11-30 — Bind missing-step repair to existing prose and evidence

Topic 21 was withheld for missing its 2100 inference even though the saved brief states it. The first quote recheck inverted the good/bad controls. Requiring the literal case values in the corroborating span corrected both. The opt-in upstream handoff now identifies the exact rejected bundle. It does not yet attribute delivered-media issues to their owners.

## 2026-11-30 — Share the durable content repair budget

Opt-in staging runs share three repair tickets with brief synthesis. Local rewrites and a return to the brief worker spend from the same ledger, whose next ticket survives restart. The frozen baseline still uses the historical route. Artifact-bound owner repair and delivered-media proof are separate work.

## 2026-11-30 — Validate paper panels with the real compositor

- The three-beat shadow prototype's first storyboard passed the old
  preflight. Its opening and evidence each centered a rectangle at x=.70
  with width .80, beyond the frame. Replaying the unedited marks through
  Pillow composition rejected both as `shape outside safe bounds`.
- Research-only preflight now composes the complete projected paper
  overlays before submitting, so coordinate, spacing and drawable-length
  errors reach bounded local repair. Exact analytical panels still go
  through their existing native route. Pixel success at preflight remains
  separate from meaning at the cue in the final MP4.
- The existing named-mark verifier detects the zero-contrast discs and a
  required occluded region on a different illustration. Its fixed 83%
  retained-area threshold also rejects a clearly visible narrow annulus.
  Do not reuse this threshold for every visual relationship.


## 2026-11-30 — Bind the visual mode to the local writer's choice

- `layer-repair-shadow`: swapping paint order cleared containment at beats 2
  and 5, but the wider mark still contributed zero pixels against the wall.
  The supposedly different beats were pixel-identical at phone size. W3C
  [non-text contrast guidance](https://www.w3.org/WAI/WCAG22/Understanding/non-text-contrast.html)
  distinguishes the essential graphic from decorative changes.
- V15 lets the local writer choose the exact visual operation at its cue and
  constrains the layout call to that mode. It can use existing ray and
  common-scale band renderers; no topic-name branch or renderer-generated
  narration. V5 reader intake tests the actual objective against the whole
  explanation. Both are selectable staging candidates.
- A detached, otherwise matching checkout with only the narrative skill
  absent cleared intake and withheld before submission. Receipt:
  `researched-video/astra-build/writer-skill-off/terminal-outcome.json`.


## 2026-11-29 — Locate the earliest failed handoff

- Sentence-boundary evidence retrieval on the same CCNY document recovered
  the causal passage, and the live shadow brief passed synthesis and the
  first-time reader check. The first authored presentation then referenced
  a spoken line that did not exist. Version 8 nests visual-beat annotations
  in the authored lines, while the compiler still independently rejects
  missing, ambiguous, or out-of-order cue phrases. The model still decides
  when to show each visual.
- The previous shadow layouts repeatedly used a symmetric target when they
  meant to show one open ray and one blocked ray. The authored screen can
  now request a physically checked nearby partially lit point. Two shifted
  geometry controls pass with matching ray receipts; fixed symmetric
  targets and the subpixel negative remain withheld.

## 2026-11-29 — Public-path replay

- `PYTHONPATH=~/git/brief-generator` enables `storygen.py run` on
  `TopicRequest/1` JSON, or use `--topic-request` for caller notes. Supply
  the staging endpoint and matching frames/video checkouts with native
  validation. The standalone companion command is `python -m briefgen
  prepare ...`.
- Current experiments explicitly select `BRIEFGEN_PASSAGE_SKILL=v2`,
  `BRIEFGEN_SYNTHESIS_SKILL=v6`, `BRIEFGEN_REVIEW_SKILL=v3`,
  `RESEARCHED_INTAKE_SKILL=v4` and `RESEARCHED_WRITER_SKILL=v6`. Retrieval
  configuration and an optional four-checkout freeze are recorded separately.
  See the companion README for the broker. These versions are not yet a
  supported deployment.
- Independent reader check accepted the complete prepared shadow brief,
  then the writer-disabled run stopped without submission. It rejected
  the paired missing bridge before authoring. The unsupported example
  control failed the source binding. Replaying the vague request in the
  same directory returned the identical first outcome, without research
  or a submission. Expensive-stage interruption tests remain unqualified.

## 2026-11-29 — Exact media comparison and authoring experiments

- Matched control with byte-identical narration and one changed equation,
  `75/100 = 95%` at 20.83 s. Broad observation missed the decisive equation
  and withheld both exports. Literal diagram observation read both correctly,
  but the first judge still called `48/60` wrong. With exact Python arithmetic
  facts, the reviewer cleared the intact control and withheld the altered
  MP4 for the actual mismatch. This was an evaluator-guided diagnostic.
- The initial storyteller duplicated coordinate-heavy output or used invalid
  speech-group IDs. The compact format improved length but could yield
  malformed visual marks, and valid-looking shapes did not prove sightlines.
  Separate model-authored narration from layout; number transport IDs without
  changing authored wording or cues. Test a renderer primitive whose blocker
  intersections are checked geometrically instead of inferred from labels.

## 2026-11-29 — Independent intake diagnostic

- The v1 intake returned `brief_repair_required` on the prepared shadow
  control before the author; it claimed the penumbra definition was missing
  while recommending the same wording already present. Pin v2 separately to
  compare the complete explanation and a deliberately missing causal link.
- The warm-cache, offline negative reached `research_unavailable` through
  `storygen.py run`, with no intake call or render submission.

## 2026-11-29 — New public route

- Baseline: story `c89afc51e1be`, frames `1b1ad157969d`, video `37502f4cef47`; new companion repository started at `87f3ef665676`. The `TopicRequest/1` route calls live preparation; `BriefBundle/1` enters the same independent intake.
- Authoring is mandatory after intake, with separate local calls for critique and delivered review. Native paper geometry and the staged lesson renderer are the first execution capabilities. No new-route MP4 is authorized for delivery.
