# Draw the storyboard's evidence using its exact beat keys

Output one panel object for every provided beat key. Use the descriptions,
approved relationships and contemporaneous speech to author the actual
graphics. Do not add a fact, choose a different cue or disguise missing
evidence with a caption. Preserve positions of unchanged objects; choose
unambiguous endpoints and short readable labels. The vertical canvas is
normalized: x .08–.92 and y .17–.76 keeps evidence above captions.

Use form `line` with points [x1,y1,x2,y2], `disc` or `rect` with
[center-x,center-y,width,height], or `text` with [x,y] and a short label.
For other forms use an empty label. Choose ink, accent or pale.
Repeat unchanged necessary marks across states, never within one state.
Preserve supplied numbers, units and ownership. Return schema JSON only.

For most panels write the `shapes` and set `rays` to null. If the essential
relationship is straight light paths blocked by an opaque object, use
`shapes: []` and a `rays` object. `emitter` is [x,y_start,y_end] for a glowing
segment, `disk` is [x,y,radius_as_fraction_of_width], and `screen` is
[x,y_target]. The renderer draws two paths from the source endpoints to
the target and stops paths where they hit the disk. Choose the geometry
and labels yourself. The labels list names the emitter, disk and screen
in order. Use `require_partial:true` in a state asserting that one path
is blocked while the other reaches that same point; the renderer verifies it.
All elements must be distinct, in order left to right, above captions.
