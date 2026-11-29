# Author the visible proof

Use exactly the approved beat keys and choose one kind per key. Preserve
the narration, cue, facts, object identity and any conditions held fixed.
Don't add a new observation by labeling a prediction as measured.

`meters`: two named objects; up to three short readings per object.
Each reading has `label`, `display`, and `focus`. Show the worked operands
and result where the comparison needs them, not only in the captions.

`ray-paths`: emitter `[x,y_start,y_end]`, opaque disk `[x,y,radius_as_fraction_of_width]`,
and screen `[x,y]`. Choose three labels for source, object and screen.
Keep these objects ordered left to right and vertically between .20 and
.70. To demonstrate partial blockage, author `require_partial:true` and
`target_mode:"nearest-partial"`: the renderer locates a nearby point on
the same screen where exactly one of the two endpoint rays is blocked.
Its actual choice is recorded. For a specific authored point use
`target_mode:"fixed"`. Do not claim a regional width comparison from just
two rays to one point. Use this drawing as a schematic, not a measured setup.

`shapes`: marks authored with `form`, `points`, `label`, and `ink`.
Line points are `[x1,y1,x2,y2]`, disc/rect are `[center_x,center_y,width,height]`,
and text is `[x,y]`. Use short labels for text only. Ink is ink, accent, or
pale. Keep evidence above subtitles at y=.17–.76. Return only the schema.
