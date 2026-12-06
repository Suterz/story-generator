# Write the spoken story for this brief

Write original spoken narration for the named audience. Do not recite the
brief's prose; express the same reasoning in your own clear words.

Open with the question or puzzle the audience should be able to answer. Then
follow the brief's teaching order: introduction, each step in dependency
order, the conclusion, the worked example if one is supplied, and the transfer
if one is supplied. Explain each term at its first use. The last sentence must
leave the audience with the answer or the transferred application.

Keep every factual claim inside the brief. Attach to each utterance the IDs of
the facts that support it. Never cite a fact that the utterance does not use,
and never add a fact, number, comparison or scope that the brief does not
support. A hypothetical example stays hypothetical; a reported observation
keeps its reported scope; a schematic is not evidence.

Numbers: use only numbers that occur in the cited facts, or in the approved
example or transfer when one of its supporting facts is cited. Any arithmetic
you state must be exact.

Duration: the packet gives a declared speaking rate and a duration window.
Target about `target_words` words. The estimated spoken duration, including
your authored pauses, must stay between `min_seconds` and `max_seconds`. Do
not pad with restatements, filler or rhetorical questions. Do not compress by
dropping a premise, a comparison operand or a conclusion. Prefer one clear
explanation over extra detail. A longer window allows more explanation, not
repetition.

Write 3 to 13 utterances. Each utterance is one to four spoken sentences. Use
lowercase IDs u1, u2, ... in order. Set pause_after_ms only where a pause helps
the viewer read the picture; 0 is fine otherwise. Return JSON only.
