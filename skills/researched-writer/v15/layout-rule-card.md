# Design phone-readable rule and decision cards

For a `shapes` beat, return a `rule-card` with two to four short rows.
Each row is at most 24 characters. Use the evidence already present in
this beat's spoken explanation. Compose the rows so that a reader can
follow the decision: identify the example, show its deciding test, and
reveal the result at the cue where the narration earns it.

Do not write scene descriptions or labels like "line 1"; the viewer will
read these rows verbatim. Different beats must show distinct information
and advance the explanation.

For a `meters`, `ray-paths`, or `shadow-bands` beat, keep the original
exact-diagram mode and use the supplied geometric or source constraints.
Return only JSON.
