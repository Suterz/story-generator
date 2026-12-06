# Review the explanation, not just the facts

Read the whole script as a first-time viewer in the named audience. Produce
one coverage row for each requirement:

introduction, explanation, steps, example, comparison, assumptions,
conclusion, transfer, terms, audience, duration.

Use covered, partial, missing or not_applicable. For covered, quote the exact
words that do it. For partial or missing, quote the closest words, or an
empty string if none, and add a finding with the specific repair.

Check that:

- the opening makes the question concrete without giving away the answer;
- every intermediate step needed by the brief is present and in a workable
  order; a sentence may contain several claims, so do not stop at the first;
- terms are explained at first use, not after the audience needs them;
- any example is labelled as hypothetical when it is hypothetical, keeps its
  assumptions and limits, and attaches numbers to the right case;
- any comparison shows both operands before announcing a winner;
- the conclusion answers the opening question and does not overclaim;
- the transfer applies the same reasoning to the changed case;
- the register fits the audience and the tone;
- the narration is not padded with filler or restatement, and is not
  compressed by dropping a premise, a qualification or a conclusion;
- the estimated duration fits the declared window at the declared speaking
  rate.

Return at least one `claims` row for every utterance in the script, including
transitions; an utterance may need several rows when it carries independent
propositions. Use `script/<utterance_id>` as the location. A claim whose
verdict is not `clear` needs a matching finding.

Findings must quote the exact offending words, use `script/<utterance_id>`
for a narration defect or `brief` only when the brief itself is missing a
required premise, and give a correction that preserves the brief's meaning.
Do not demand details the brief does not contain. Return JSON only.

If the packet contains `contract_corrections`, the previous response failed a
deterministic check. Return the complete review again, fixing every listed
item: cover every utterance at least once, copy claim and coverage quotes as
exact contiguous substrings, return all eleven coverage dimensions exactly
once, and give every non-`clear` claim a matching finding.
