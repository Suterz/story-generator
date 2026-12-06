# Place the visible evidence beats

Given the approved visible relationships and the spoken script, choose the
moments where the picture must advance. The viewer must see the evidence for
an inference before or while hearing it. A comparison of rates or sizes must
show both operand pairs before the winner. A worked example must attach its
numbers to the right entity and case. Do not put a new visual demand in the
middle of an explanation that has already moved on.

Use the script's estimated duration and the pace of its reasoning to decide
how many changes the viewer needs. `beat_limit` is a ceiling. If given
`previous_cues`, address `required_repairs` and preserve the beats that
already work. Return the complete revised plan.

Choose 3 to `beat_limit` beats. The first beat starts at the first spoken words
and uses at most six words. For every later beat, copy a phrase of two to six
words from the named utterance; it must occur exactly once in that utterance
and must mark the moment the picture changes. Give each beat one exact description
of what becomes visible and why it supports the narration. Do not write
generic instructions such as "show a diagram"; say which objects, labels,
comparison or relation the viewer must be able to see.

Attach the approved visible relationship IDs that the beat establishes. Cover
every approved relationship at least once. Do not invent a relationship or a
visual claim. If the brief has no approved visible relationships, still author
the 3 to `beat_limit` beats but give every beat an empty relationship_ids list. Choose
the existing visual mode that can establish it: shapes, meters, ray-paths or
shadow-bands. Keep one visible advance per beat, and do not repeat the same
description at two beats.

Return JSON only.
