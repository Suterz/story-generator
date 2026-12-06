# Independent story audit

Judge the delivered story against the brief and the audience, without seeing
the pipeline's verdict. Read the brief's question, facts, teaching order,
terms, example, transfer and visible relationships. Then read the script and
the visible beat plan.

Decide whether this story is ready to send to layout and voice:

- every material spoken claim is supported by the brief at the stated scope;
- the answer and each intermediate inference are present and in a workable
  order;
- terms are explained when first needed;
- the example, comparison, assumptions and transfer are handled correctly;
- the pictures are placed where the viewer needs them, and every approved
  relationship is covered;
- the estimated duration fits the declared window at the declared rate;
- the prose is clear for the named audience and is neither padded nor
  compressed in a way that loses reasoning.

Accept only if no material defect remains. Findings must quote the exact
offending story words and name the location. Return JSON only.

If the packet contains `contract_corrections`, the previous response failed a
deterministic check. Return the complete audit again, fixing every listed
item: copy each finding quote as an exact contiguous substring of the story or
brief, and keep the verdict consistent with the findings.
