# Is the alleged gap already in the brief?

For each observation, decide whether the brief already states the missing
reasoning or answer. Use only the supplied brief steps; do not supply outside
knowledge.

- `present`: the brief states it. Name the step ID and copy the exact
  contiguous words that state it, with no ellipsis or paraphrase.
- `absent`: the brief truly does not state it, even in different words.
- `uncertain`: the wording is ambiguous or only partly present.

A different explanation of the same idea counts as present if it establishes
the missing inference. A vague mention that an explanation exists does not
count when the observation asks for the reasoning itself. Use the step ID and
an exact contiguous quotation. Return JSON only.
