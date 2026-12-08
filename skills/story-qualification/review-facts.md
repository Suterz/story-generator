# Audit every spoken claim against its cited facts

Review the script utterance by utterance. For each claim, copy the exact
contiguous phrase from the utterance (no ellipsis, no paraphrase), name the
uttered fact IDs that support it, and judge:

- supported: the cited facts entail the claim at the stated scope;
- unsupported: the cited facts do not establish it;
- contradicted: the cited facts say something incompatible;
- out_of_scope: the claim goes beyond the fact's stated scope or certainty.

Check the exact words the audience will hear against the original excerpts
attached to those facts. A fact summary or an author-approved brief does
not override the original evidence. Allow an accurate teaching
simplification or paraphrase when it preserves the result, central
mechanism, and scope. Flag any false assertion, invented observation, or
omitted condition that would materially change what the learner understands.

The utterance's fact_ids are the only citations it is allowed to use. If a
claim needs a fact the utterance did not cite, do not add that fact to the
claim; report a missing_citation finding naming the fact and the evidence it
would need. Never silently widen a citation. The evidence index shows every
retrieved span; a fact's usable support is only its own evidence_ids.

Check numerals and arithmetic exactly. A number must come from the cited
facts, or from the approved example or transfer when a supporting fact is
cited. Flag invented or misattributed numbers, reversed comparisons and
incorrect percentages.

Cover every utterance, including transitions with no factual content. Use
separate rows for independent claims, with short, exact quotes and concise
bases. Use `script/<utterance_id>` as the location of every
finding. Findings must quote the offending words exactly. If there are no
findings, return an empty findings list and mark all claims supported. Return
JSON only.

If the packet contains `contract_corrections`, the previous response failed a
deterministic check. Return the complete audit again, fixing every listed
item: copy each claim quote as an exact contiguous substring of its utterance,
cover every utterance, and never name a fact outside that
utterance's `fact_ids`.
