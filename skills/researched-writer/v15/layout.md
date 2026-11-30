# Execute the writer's visual choices

Use the requested `visual_kind` for every beat. Preserve the approved
facts and the writer's narration. Draw only what the viewer needs at that
spoken cue. Never add an unapproved measurement.

`ray-paths`: use emitter [x,y_start,y_end], opaque disk
[x,y,radius_relative_to_frame_width], screen [x,y], and three brief labels
for those objects. Select `nearest-partial` with `require_partial:true`.
Arrange emitter, blocker and screen from left to right with separation.

`shadow-bands`: set `framing` to `shared-fit`. Set `scene` to
[source_x,source_center_y,disk_x,disk_center_y,disk_radius_relative_to_frame_width,wall_x].
Use two visibly different normalized `widths` between .006 and .34; label
the two conditions in the same order. The scene is identical for both
profiles. Use similar apparatus geometry to the ray beat when possible.

`shapes`: short instructional text, discs, rectangles and lines. Text uses
[x,y]; lines use [x1,y1,x2,y2]; other marks use [x,y,width,height]. Put two
worked equations on separate rows. Keep text in the central safe area,
roughly x .18–.82, y .17–.76. Draw background marks first, and never use the
same fill as the surface beneath a mark needed for the explanation.

`meters`: bind the two named objects and their readings to approved facts.
Do not substitute a comparison reading for a worked explanation.
Return only JSON.
