"""Exercise validators not expressible in the frozen JSON Schema."""
import hashlib
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

from PIL import Image
from pydantic import ValidationError
from storyboard_renderer.compose import approved_text, compose, font_for
from storyboard_renderer.daily_visual import exact
from storyboard_renderer.frame_api import Panel, Session
from storyboard_renderer.grounding import NeedsReview
from video_renderer import api


def check_label_spacing(panel, session, temp):
    """Use real renderer font boxes for labels with authored coordinates."""
    size = session.canvas
    base = temp / "empty.png"
    Image.new("RGB", size, "white").save(base)
    found = []
    for label in panel.overlays:
        if label.type not in ("text", "label"):
            continue
        text = approved_text(label.text or "", session.values)
        # Anchored labels need generated geometry before overlap can be
        # checked, but glyph coverage does not depend on that geometry.
        font_for(text, max(1, round(size[0] * .05)))
        if not isinstance(label.at, list):
            continue
        alpha = temp / "label-alpha.png"
        compose(base, [label], "", session.values, {}, size, temp / "label.png",
                alpha, theme=session.graphic_theme)
        with Image.open(alpha) as im:
            box = im.getchannel("A").getbbox()
        if not box:
            continue
        for other, previous in found:
            intersect = (min(box[2], previous[2]) - max(box[0], previous[0]),
                         min(box[3], previous[3]) - max(box[1], previous[1]))
            if min(intersect) >= 4:
                raise ValueError(f"{panel.key}: labels {other!r} and {label.text!r} overlap at phone size; separate them")
        found.append((label.text, box))


def check_covered_shapes(panel):
    shapes = [overlay for overlay in panel.overlays if overlay.type == "shape"
              and overlay.shape in {"disc", "rect"} and overlay.at is not None and overlay.extent]
    for index, shape in enumerate(shapes):
        for later in shapes[index+1:]:
            if (shape.shape == later.shape and shape.at == later.at
                    and all(a <= b for a, b in zip(shape.extent, later.extent, strict=True))):
                raise ValueError(f"{panel.key}: a later {later.shape} at {later.at} completely covers an earlier "
                                 f"one at the same center (extents {later.extent} over {shape.extent}). "
                                 "If both are intended to remain visible, draw the larger background first "
                                 "or place the shapes apart.")


def check_paper_geometry(panel, session, temp):
    """Run the actual compositor before submitting authored paper panels."""
    base = temp / "geometry-paper.png"
    output = temp / "geometry-panel.png"
    Image.new("RGB", session.canvas, "white").save(base)
    try:
        compose(base, panel.overlays, "", session.values, {}, session.canvas,
                output, temp / "geometry-alpha.png", theme=session.graphic_theme)
    except NeedsReview as error:
        raise ValueError(f"{panel.key}: {error}") from error
    return hashlib.sha256(output.read_bytes()).hexdigest()


def main():
    raw = json.load(sys.stdin)
    try:
        model = api.episode_model(raw) if "chapter_starts" in raw else api.Video
        video = model.model_validate(raw)
        session = Session.model_validate(video.visual)
        evidence = {}
        previous = None
        with TemporaryDirectory(prefix="storygen-preflight-") as folder:
            for beat in video.beats:
                panel = Panel.model_validate({**beat.panel, "key": beat.id,
                                              "parent_panel_id": "a" * 32 if beat.parent else None})
                raster = None
                if raw.get("lesson_contract") == "research/1" and panel.daily:
                    image = Path(folder) / "diagram-check.png"
                    evidence[beat.id] = exact(panel.daily.data, session.canvas, image)
                    raster = hashlib.sha256(image.read_bytes()).hexdigest()
                    evidence[beat.id]["panel_png_sha256"] = raster
                if raw.get("lesson_contract") == "research/1":
                    check_covered_shapes(panel)
                    if not panel.daily and panel.overlays:
                        raster = check_paper_geometry(panel, session, Path(folder))
                if raster and previous and raster == previous[1]:
                    raise ValueError(f"{beat.id}: composed pixels repeat {previous[0]} despite the new visual cue")
                previous = (beat.id, raster) if raster else None
                check_label_spacing(panel, session, Path(folder))
    except ValidationError as error:
        for entry in error.errors(include_url=False, include_input=False):
            print(f"{entry['loc']}: {entry['msg']}")
        return 2
    except (ValueError, NeedsReview) as error:
        print(error)
        return 2
    if "--evidence" in sys.argv[1:]:
        print(json.dumps({"checked_exact_panels": evidence}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
