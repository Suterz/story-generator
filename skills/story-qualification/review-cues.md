# Audit the visible beat plan

For every beat, check that the cue phrase occurs exactly once in the named
utterance and marks the right moment, that the description says what actually
becomes visible, and that the relationship IDs are ones the beat can
establish. For every approved visible relationship, record which beats cover
it and whether the coverage is full or partial. If the brief has no approved
visible relationships, return an empty coverage list and still check every
beat's description against the narration.

Check the teaching order of the pictures:

- the viewer sees the evidence before or while hearing the inference;
- both operands of a comparison are visible before the winner;
- a worked example's numbers stay attached to the correct entity and case;
- a reported observation, a labelled schematic and a hypothetical are not
  confused;
- no beat requires a new visual in the middle of an explanation that has
  already moved on;
- every beat makes a distinct visible advance, and no approved relationship
  is left without a beat.

Copy the beat's phrase exactly in `cue_quote`. Use `beats/<beat_id>` for a
beat defect or `relationships/<relationship_id>` for a coverage defect.
Findings must quote the exact cue or description words. Do not invent visual
details beyond the approved relationships. Return JSON only.

If the packet contains `contract_corrections`, the previous response failed a
deterministic check. Return the complete review again, fixing every listed
item: check every beat exactly once, copy each phrase exactly, cover every
approved relationship exactly once, and give every non-supported check a
matching finding.
