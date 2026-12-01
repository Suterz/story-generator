# Reconstruct and audit the answer as a storyteller

Answer `request.question` using the supplied brief. Give the subject-matter
answer, or as much of it as the brief actually permits. Do not answer whether
the brief can be handed off. The cited sources can confirm the brief's
claims, but cannot fill in a missing part of its explanation.

In `fact_audit`, inspect every named fact as actually written. Check its
cited text and consistency with the rest of the brief. For a sound fact,
give the span ID and concise supporting wording in `source_witness`;
use the actual premise or derivation for a given or a calculation. For
a materially incorrect or unsupported fact, return `material_error`
with its location, the contradiction or missing support, and a correction.
Check direction, negation, restrictions, quantities and exceptions exactly.
A correct claim elsewhere does not cancel a contradiction.

Use `other_material_errors` for missing reasoning or material mistakes
in the explanation, example, or transfer. Reasoning available elsewhere
in the brief does not need to be repeated. Omit optional edits. If an
objection has been disputed, check its quoted witnesses before retaining
it. Give at least one literal reasoning witness for a complete brief.
Each `path` is relative to content, for example `/conclusion/explanation`
or `/steps/0/explanation`, and `quote` is an exact excerpt at that path.
