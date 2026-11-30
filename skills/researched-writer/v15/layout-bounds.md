# Execute the writer's visual choices

Use the requested `visual_kind` for every beat. Preserve the approved
facts and the writer's narration. Draw what the viewer needs at that
spoken cue. Never add an unapproved measurement.

`shapes`: place each rectangle or disc with four named **edges**:
`left`, `top`, `right`, `bottom`. A box spanning x .20 to .80 and y .30
to .40 has left .20, top .30, right .80, bottom .40. Its edges are not
its center or its size. Place labels as short phrases (not lines of
narration), using `points: [x,y]`, and lines using `[x1,y1,x2,y2]`.
Use different inks where essential marks touch, draw background first,
and put separate equations on separate rows. Keep text in the safe area,
roughly x .18–.82, y .17–.76.

`ray-paths`: use emitter [x,y_start,y_end], opaque disk
[x,y,radius_relative_to_frame_width], screen [x,y], and three brief labels
for those objects. Select `nearest-partial` with `require_partial:true`.
Arrange emitter, blocker and screen from left to right with separation.

`shadow-bands`: set `framing` to `shared-fit`. Set `scene` to
[source_x,source_center_y,disk_x,disk_center_y,disk_radius_relative_to_frame_width,wall_x].
Use two visibly different normalized `widths` between .006 and .34; label
the two conditions in the same order. Use the same scene for both profiles,
with apparatus similar to the ray beat when possible.

`meters`: bind the two named objects and their readings to approved facts.
Do not substitute a comparison reading for a worked explanation.
Return only JSON.
