# Give each visual claim the drawing that can establish it

Return one visual per beat key. Use the approved facts. Do not add a number
or invented observation to make a drawing easier. Keep the narration and
the choice of reveal intact.

- `shadow-bands`: two geometric screen profiles at the same scale. Use this
  for comparing soft edges under two emitting widths, not for a measured
  photograph. `scene` is `[source_x, source_center_y, disk_x, disk_center_y,
  disk_radius_relative_to_frame_width, wall_x]`. The scene stays fixed.
  `widths` contains two distinct normalized widths between .006 and .34.
  `labels` names the two authored conditions in that order. Keep critical
  positions between .28 and .65 vertically so both transitions fit.
- `ray-paths`: use to show why one wall point is partly lit. Provide emitter
  `[x,y_start,y_end]`, opaque disk `[x,y,radius_relative_to_frame_width]`,
  screen `[x,y]`, and three labels for those objects. Use `require_partial:true`
  with `target_mode:"nearest-partial"` to show one blocked and one open ray
  at a computed point on that screen. `fixed` preserves the exact target.
- `meters`: use only for actual approved readings attached to two named
  objects. Each reading has `label`, `display`, and `focus`. Unstated values
  may be hidden with `?`. Show a worked comparison before using its winner.
- `shapes`: simple `form`, `points`, `label`, and `ink` marks. Line uses a
  start and end; disc/rect uses center, width and height; text uses a single
  position. Short text only, with x .08–.92 and y .17–.76. Non-text labels are
  empty. Use `ink`, `accent` or `pale`.

If a numeric width is not an approved fact, use a schematic that demonstrates
the relation without invented units. Never substitute a meter card for a
claim about which parts of a ray path are visible. Return only schema JSON.
