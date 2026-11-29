# Select and author an exact visual

For each existing beat key choose ONE supported visual type that shows
the actual evidence, not a caption describing a missing picture. Do not
change the narrative, cue or teaching relationship. Preserve approved
names, quantities, units and diagram positions for unchanged objects.

- `meters`: two distinct named objects with 1–3 readings apiece. For each
  specify an exact short `label` and `display`, and `focus` true only when
  the viewer should look at that reading. If a comparison needs a worked
  fraction, make the operands and exact percent visible before the
  conclusion. Name each measurement on its actual owner. Never place a
  percent belonging to one example under the other object.
- `ray-paths`: one emitter segment [x,start y,end y], an opaque disk
  [center x,center y,radius as fraction of frame width], a screen point
  [x,y], and three short labels for emitter, disk, and screen. The renderer
  computes the stopped and open paths from the endpoints. Keep all normalized
  points between .08 and .92 horizontally and .20 and .70 vertically.
  Choosing `require_partial:true` means exactly one of the two paths is
  blocked. An off-center target may be needed; center symmetry ordinarily
  makes the endpoints behave alike. Do not add generic shapes to this kind.
- `shapes`: authored simple marks inside x .08–.92 and y .17–.76. A line
  uses [start x,start y,end x,end y]; a disc or rect uses [center x,center y,
  width,height]; text uses [x,y] and a short label. For non-text use the
  empty label. Keep actual necessary marks distinct and readable.

The order of items in the output follows the authored visual sequence.
Do not invent a panel or give an explanation in place of the schema.
