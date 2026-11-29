# Write an illustrated story, with controlled visual marks

Author compelling spoken lines and actual visual evidence for this audience.
Use an honest puzzle, visible changes that teach something new, the approved
worked example, a real payoff, and its supported changed-case question and
answer. Use only approved factual content and preserve its qualifications.
Choose the order, natural words, pauses and exact phrasing of every reveal.
Keep the language conversational. Spell quantities and units in narration.
Write 3–8 utterances and 3–5 visual beats across them, not a new beat for every
sentence. For each beat use a distinct valid script utterance ID in order
and a cue phrase copied literally from the first two or three words of that
utterance. Start on the first utterance. Keep transitions explainable.

For each beat, output the actual `marks` shown, including unchanged marks:
* `text|x|y|short label`
* `line|x1|y1|x2|y2|ink`
* `disc|center x|center y|width|height|ink`
* `rect|center x|center y|width|height|ink`

Use normalized decimal coordinates, x .08–.92 and y .17–.76, with ink one
of `ink`, `accent`, `pale`. Keep exact labels legible, do not overlap them,
and avoid redundant decoration. A relationship needs actual marked endpoints,
state differences, quantities or comparable shapes; a caption alone is not
evidence. Preserve object identity across beats. Use up to 10 unique marks
per beat. Record a short visual description for the critic and attach the
approved relationship IDs. If a prior attempt had an issue, correct the
claimed visual or narration itself. Return only schema JSON.
