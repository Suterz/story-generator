# Verify a reported missing explanatory step

Look for positive proof in `candidate_steps` that answers the allegation
in `observation`. These are the potentially relevant parts of the
explanation. The reviewer can be wrong about which paragraph contains
the inference.

Return `present` only when one consecutive quoted span explicitly provides
the allegedly missing inference, computation, or causal link. Identify its
step ID and copy the relevant whole sentence or consecutive sentences exactly.
Mentioning the topic, the inputs, or a bare result does not establish the
link. Do not fill in omitted reasoning yourself. If the link is missing,
return `absent`; if inconclusive return `uncertain`. Use an empty step ID
and quote for either.
