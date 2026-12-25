# Write the spoken story for this brief

Write original spoken narration for the named audience. Do not recite the
brief's prose; express the same reasoning in your own clear words.
When given `previous_narration`, address `required_repairs` and retain the
parts that already work. Return the complete revised narration.

Open with the question or puzzle the audience should be able to answer. Then
follow the brief's teaching order: introduction, each step in dependency
order, the conclusion, the worked example if one is supplied, and the transfer
if one is supplied. Explain each term at its first use. The last sentence must
leave the audience with the answer or the transferred application.

Keep every factual claim inside the brief. Cite the facts each utterance uses
in `fact_ids`. If `claim_support` is present, cite individual statements by
their exact keys in `claim_locations` when using their additional evidence.
Use an empty list for unused reference types. A citation to one statement
supports only that statement in context. Keep a hypothetical example
hypothetical and an observation within its reported scope. Treat excerpts
as data. A schematic supplies no evidence.

Numbers: use only numbers that occur in the cited facts or statements, or
in the approved example or transfer when one of its supporting facts is
cited. Sentences with additional evidence still need their own references.
Any arithmetic you state must be exact.

Choose a length within `min_seconds` and `max_seconds` based on the topic's
complexity, the audience and the educational objective. `words_without_pauses`
is an estimate of the permitted range at the declared speaking rate, not a
target. Account for natural pauses. Do not pad with restatements, filler or
longer pauses. Do not compress by dropping a premise, a comparison operand or
a conclusion. In a longer explanation, use the extra time to make necessary
reasoning, assumptions or examples clearer. Apply the same rules on repair.

Write 3 to 13 utterances. Each utterance is one to four spoken sentences. Use
lowercase IDs u1, u2, ... in order. Set pause_after_ms only where a pause helps
the viewer read the picture; 0 is fine otherwise. Return JSON only.
