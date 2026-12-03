from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from PIL import Image

from .config import load_config
from .frames import Frame
from .job_builder import canvas_asset
from .models import LevelState
from .package_builder import level_paths
from .renderers import FootprintRejected, PlaceContext, get_renderer, load_image
from .state_store import append_event, atomic_write_json, read_json, sha256_file, utc_now

Image.MAX_IMAGE_PIXELS = None

__all__ = ["FootprintRejected", "accept_result", "ingest_result", "unaccept_result"]


def _job_for_attempt(paths: dict[str, Path], attempt: int | None) -> tuple[Path, dict[str, Any]]:
    manifest = read_json(paths["manifest"])
    if attempt is None:
        latest = manifest.get("latest_job")
        if not latest:
            raise ValueError("level has no generation job")
        job_path = Path(latest)
    else:
        job_path = paths["root"] / "jobs" / f"attempt_{attempt:03d}" / "job.json"
    if not job_path.is_file():
        raise FileNotFoundError(f"generation job does not exist: {job_path}")
    return job_path, read_json(job_path)


_PLACEMENT_HASHES = ("generation_mask", "locked_mask", "locked_pixels")


def _same_padding(job: dict[str, Any], level_manifest: dict[str, Any]) -> bool:
    """Whether an older job still places against the level as it is now.

    The revision also moves when only the soft base picture changes -- a refine sends a placed
    image as the base, and the next normal run sends the plain one back -- and that leaves every
    earlier attempt refused although its padding, padding mask and shape are byte-identical.
    Those three are all that placing a generation uses, so they decide it.
    """
    current = level_manifest.get("hashes", {})
    return all(
        job.get(f"{name}_hash") and job.get(f"{name}_hash") == current.get(name)
        for name in _PLACEMENT_HASHES
    )


def _select_padding(spec, locked_mask):
    """Whether to paste the neighbours' strips at all.

    Pasting is what makes two levels share identical pixels at their join. It also drops one
    level's rendering of a piece of ground on top of another's, and the two can disagree
    visibly even when their brightness and detail match -- so being able to re-place without
    it, and look, is the only way to tell the paste apart from a bad generation.

    Re-placing costs no API call, so this is free to toggle.
    """
    spec = (spec or "all").strip().lower()
    if spec == "none":
        return Image.new("L", locked_mask.size, 0), "none"
    return locked_mask, "all"


def _feather_alpha(locked, pending, feather: int):
    """How much of the padding each pixel takes in a feathered paste (see below)."""
    import cv2
    import numpy as np

    # Signed distance from the join: positive going into the padding, negative going into the
    # new art. Half weight exactly on the boundary, so neither side owns it.
    into_padding = cv2.distanceTransform((~pending).astype(np.uint8), cv2.DIST_L2, 3)
    into_new = cv2.distanceTransform((~locked).astype(np.uint8), cv2.DIST_L2, 3)
    signed = np.where(locked, into_padding, -into_new)
    alpha = np.clip(0.5 + signed / (2.0 * float(feather)), 0.0, 1.0)
    return np.where(locked | pending, alpha, 0.0)


def _paste_padding_feathered(
    normalized, locked_pixels, locked_mask, pending_mask_image, feather: int
) -> None:
    """Paste the padding, fading it across the join so there is no hard line.

    The ramp spans the boundary rather than stopping at it: it reaches ``feather`` px into the
    padding on one side and ``feather`` px into the newly painted area on the other, so both
    sides move toward each other. Fading only inside the padding leaves the level's own
    terrain untouched, and a step between two untouched surfaces is still a step.

    The padding's far edge -- the side shared with the neighbour -- stays fully opaque, so
    those pixels remain byte-identical and the levels still tile.
    """
    import cv2
    import numpy as np

    locked = np.asarray(locked_mask, dtype=np.uint8) > 0
    pending = np.asarray(pending_mask_image, dtype=np.uint8) > 0
    if not locked.any() or not pending.any():
        normalized.paste(locked_pixels, (0, 0), locked_mask)
        return

    alpha = _feather_alpha(locked, pending, feather)
    base = np.asarray(normalized.convert("RGBA"), dtype=np.float32)
    over = np.asarray(locked_pixels.convert("RGBA"), dtype=np.float32)
    # Outside the padding there are no padding pixels to fade in, so carry its colour outward
    # by nearest neighbour -- that is what gives the new side something to blend toward.
    _, nearest = cv2.distanceTransformWithLabels(
        (~locked).astype(np.uint8), cv2.DIST_L2, 3, labelType=cv2.DIST_LABEL_PIXEL
    )
    ys, xs = np.where(locked)
    order = np.argsort(nearest[locked])
    lookup = np.zeros(nearest.max() + 1, dtype=np.int64)
    lookup[nearest[locked][order]] = (ys[order] * base.shape[1] + xs[order])
    flat = lookup[nearest]
    spread = over.reshape(-1, 4)[flat]
    over = np.where(locked[..., None], over, spread)

    blended = base * (1.0 - alpha[..., None]) + over * alpha[..., None]
    # Rounded, not cut off: 255 blended with 255 can come out 254.99998 in float32, and a plain
    # cast made that 254 -- alpha 254 on every feathered pixel, passed on through the padding.
    blended = np.clip(np.rint(blended), 0, 255)
    normalized.paste(Image.fromarray(blended.astype(np.uint8), "RGBA"), (0, 0))


def _shift_black(image: Image.Image, dx: int, dy: int) -> Image.Image:
    """Move the content right by ``dx`` and down by ``dy``; the band it leaves is black.

    The copy colour alignment learns from. ``frame.shift_image`` fills that band by repeating
    the edge, which suits a picture that is shown, but repeated pixels paired with real padding
    would teach the colour map something the model never drew. Black pairs are dropped there.
    """
    if not dx and not dy:
        return image.copy()
    out = Image.new("RGBA", image.size, (0, 0, 0, 255))
    out.paste(image.convert("RGBA"), (dx, dy))
    return out


def _next_placement(
    attempt_dir: Path, *, warped: bool, colour_aligned: bool = False
) -> Path:
    """The next free output file for this attempt.

    The name says whether the warp ran, because that is the only thing that changes the
    geometry of what comes out: ``warp_normalize_NNN.png`` went through the fit onto the mask,
    ``placement_NNN.png`` is the generation with its padding pasted and nothing else done to
    it. Numbered so re-placing never destroys the version you were just comparing against.
    """
    if warped and colour_aligned:
        stem = "warp_colour_align"
    elif warped:
        stem = "warp_normalize"
    elif colour_aligned:
        stem = "colour_align"
    else:
        stem = "placement"
    existing = sorted(attempt_dir.glob(f"{stem}_*.png"))
    return attempt_dir / f"{stem}_{len(existing) + 1:03d}.png"


def _align_safe(root, level_id, paths, normalized, locked_pixels, locked_mask, pending_mask,
                raw_generation, *, strength, reach, learn, regions_path):
    """Method "safe": padding, the accepted cells and the lasso areas as references. The areas go
    into the result's record, so the placement can be made again."""
    from .colour_align import align_safe
    from .colour_reference import ColourReference, check_regions, with_tables

    regions = check_regions(read_json(Path(regions_path)).get("regions")) if regions_path else []
    reference = ColourReference(root)
    from_map = learn != "padding"
    original = None
    if from_map or any(r["mode"] == "cell" for r in regions):
        original = load_image(paths["dense_template"], "RGB")
    out, info = align_safe(
        normalized, locked_pixels, locked_mask, pending_mask, raw=raw_generation,
        strength=strength, reach=reach, learn=learn, original=original,
        table=reference.table(but=level_id) if from_map else None,
        regions=with_tables(reference, regions),
    )
    return out, {**info, "regions": regions}


@dataclass
class _Attempt:
    """One attempt's job and masks, checked: what a placement of its generation starts from."""

    root: Path
    config: Any
    level_id: str
    paths: dict[str, Path]
    manifest: dict[str, Any]
    job_path: Path
    job: dict[str, Any]
    source_path: Path
    generated: Image.Image
    generation_mask: Image.Image
    locked_mask: Image.Image
    pending_mask: Image.Image | None
    locked_pixels: Image.Image


def _open_attempt(root_path: Path, level_id: str, image_path: str | Path, attempt: int | None) -> _Attempt:
    config = load_config(root_path / "config.resolved.json")
    level_id = level_id.zfill(2)
    paths = level_paths(root_path, level_id)
    level_manifest = read_json(paths["manifest"])
    job_path, job = _job_for_attempt(paths, attempt)
    if job["level_id"] != level_id:
        raise ValueError("job level ID does not match ingestion level")
    if int(job["context_revision"]) != int(level_manifest["context_revision"]) and not _same_padding(
        job, level_manifest
    ):
        raise ValueError("job context is stale; refresh and create a new job")
    if sha256_file(job_path.parent / "input.png") != job["input_hash"]:
        raise ValueError("job input hash no longer matches its manifest")

    source_path = Path(image_path).expanduser().resolve()
    if not source_path.is_file():
        raise FileNotFoundError(f"generated image does not exist: {source_path}")
    with Image.open(source_path) as opened:
        generated = opened.convert("RGBA")

    pending_path = canvas_asset(job_path.parent, "pending_mask")
    return _Attempt(
        root=root_path, config=config, level_id=level_id, paths=paths, manifest=level_manifest,
        job_path=job_path, job=job, source_path=source_path, generated=generated,
        generation_mask=load_image(canvas_asset(job_path.parent, "generation_mask"), "L"),
        locked_mask=load_image(canvas_asset(job_path.parent, "locked_mask"), "L"),
        pending_mask=load_image(pending_path, "L") if pending_path.is_file() else None,
        locked_pixels=load_image(canvas_asset(job_path.parent, "locked_pixels")),
    )


def _place_drawing(a: _Attempt, *, fit_to_mask: bool, cut_to_mask: bool,
                   padding_offset: tuple[int, int]) -> tuple[Image.Image, Image.Image, dict[str, Any]]:
    """The generation on the cell's canvas as the model drew it, the copy colour align learns
    from, and the renderer's notes. Writes nothing."""
    # The renderer recorded on the job, not the one in the live config: re-ingesting an old
    # attempt must normalize it under the rules it was generated for.
    renderer_name = a.job.get("renderer", "warp")
    renderer = get_renderer(renderer_name)

    dx, dy = padding_offset
    if (dx or dy) and renderer_name != "warp":
        raise ValueError(
            f"a padding offset needs the warp renderer; this job used {renderer_name!r}, "
            "which measures and undoes its own drift"
        )
    # Snapshot before place(). A cut blacks out everything outside the new cell, including
    # the model's overlap, and that overlap is the only place the colour shift can be learned.
    raw_generation = _shift_black(a.generated, -dx, -dy)
    generated = a.generated
    if not fit_to_mask:
        from .renderers.frame import shift_image

        generated = shift_image(generated, -dx, -dy)
    normalized, info = renderer.place(generated, PlaceContext(
        level_id=a.level_id,
        canvas_size=tuple(int(value) for value in a.job["canvas_size"]),
        frame=Frame.from_dict(a.job["frame"]),
        outside_color=a.config.outside_color,
        generation_mask=a.generation_mask,
        locked_mask=a.locked_mask,
        sent_input=load_image(a.job_path.parent / "input.png"),
        rescale_below_iou=a.config.execution.rescale_below_iou,
        fit_to_mask=fit_to_mask,
        cut_to_mask=cut_to_mask,
        mask_holds_the_shape=bool(a.config.generation.get("mask_edits")),
    ))
    return normalized, raw_generation, info


def _align_drawing(a: _Attempt, drawn: Image.Image, raw_generation: Image.Image, *, method: str,
                   strength: float, reach: float, learn: str, regions_path) -> tuple[Image.Image, dict]:
    if a.pending_mask is None:
        raise ValueError("paired colour alignment requires a pending mask")
    if method == "safe":
        return _align_safe(
            a.root, a.level_id, a.paths, drawn, a.locked_pixels, a.locked_mask, a.pending_mask,
            raw_generation, strength=strength, reach=reach, learn=learn, regions_path=regions_path,
        )
    from .colour_align import align_to_paired_padding

    return align_to_paired_padding(
        drawn, a.locked_pixels, a.locked_mask, a.pending_mask, raw=raw_generation, method=method,
    )


def _paste_padding(a: _Attempt, normalized: Image.Image, padding: str, feather: int) -> None:
    # The one guarantee both renderers share, and the reason levels tile at all: the padding
    # comes back byte-identical from this job's own snapshot, whatever the model did to it.
    # Which neighbours' strips to paste. "all" (default) is the real behaviour; "none" leaves
    # the model's own art everywhere so the join can be judged without it; a list of neighbour
    # ids pastes only those. Each strip is the locked mask cut to that neighbour's recorded
    # global_box, so this needs no extra files -- job.json already says who contributed what.
    locked_mask, padding_note = _select_padding(padding, a.locked_mask)
    if feather and a.pending_mask is not None and padding_note != "none":
        _paste_padding_feathered(normalized, a.locked_pixels, locked_mask, a.pending_mask, feather)
    elif padding_note != "none":
        normalized.paste(a.locked_pixels, (0, 0), locked_mask)


def placement_preview(
    root: str | Path, level_id: str, image_path: str | Path, *, attempt: int, feather: int = 0,
    fit_to_mask: bool = False, cut_to_mask: bool = False, align_colours: bool = False,
    colour_method: str = "match", colour_strength: float = 1.0, colour_reach: float = 32.0,
    colour_learn: str = "padding", colour_regions: str | Path | None = None, padding: str = "all",
    padding_offset: tuple[int, int] = (0, 0),
):
    """What ``ingest_result`` would place with these settings, before any fix by hand and without
    writing anything: the drawing, it aligned, it with the padding pasted, how much of each pixel
    is not padding (0 to 1), and the new cell's mask (None on old jobs)."""
    import numpy as np

    a = _open_attempt(Path(root).resolve(), level_id, image_path, attempt)
    drawn, raw_generation, _ = _place_drawing(
        a, fit_to_mask=fit_to_mask, cut_to_mask=cut_to_mask,
        padding_offset=tuple(int(value) for value in padding_offset))
    aligned = drawn
    if align_colours:
        aligned, _ = _align_drawing(
            a, drawn, raw_generation, method=colour_method, strength=colour_strength,
            reach=colour_reach, learn=colour_learn, regions_path=colour_regions)
    pasted = aligned.convert("RGBA")
    _paste_padding(a, pasted, padding, feather)
    locked = np.asarray(_select_padding(padding, a.locked_mask)[0], dtype=np.uint8) > 0
    pending = None if a.pending_mask is None else np.asarray(a.pending_mask, dtype=np.uint8) > 0
    if feather and pending is not None and locked.any() and pending.any():
        rest = 1.0 - _feather_alpha(locked, pending, feather)
    else:
        rest = (~locked).astype(np.float32)
    rgb = lambda image: np.asarray(image.convert("RGB"))  # noqa: E731
    return rgb(drawn), rgb(aligned), rgb(pasted), rest.astype(np.float32), pending


def ingest_result(
    root: str | Path,
    level_id: str,
    image_path: str | Path,
    *,
    attempt: int | None = None,
    auto_accept: bool | None = None,
    feather: int = 0,
    fit_to_mask: bool = False,
    cut_to_mask: bool = False,
    align_colours: bool = False,
    colour_method: str = "match",
    colour_strength: float = 1.0,
    colour_reach: float = 32.0,
    colour_learn: str = "padding",
    colour_regions: str | Path | None = None,
    colour_edits: str | Path | None = None,
    padding: str = "all",
    padding_offset: tuple[int, int] = (0, 0),
) -> dict[str, Any]:
    """Normalize a generated image for its job.

    ``padding_offset`` is (dx, dy) in whole canvas pixels: how far the padding had to move,
    right and down, to sit on the generation. The generation is moved back by it, so the
    colour pairs and the padding paste line up with what the model drew. With the warp on,
    the warp does the placing and the offset only corrects the colour pairs. The frame
    renderer measures and undoes its own drift, so an offset there is refused.

    ``colour_edits``: a colour_edits.json of fixes by hand (``colour_edits.py``), applied after
    the colour align, with any method or none, and before the padding is pasted.
    """
    root_path = Path(root).resolve()
    a = _open_attempt(root_path, level_id, image_path, attempt)
    run = read_json(root_path / "run.json")
    level_id, paths, job_path, job = a.level_id, a.paths, a.job_path, a.job
    level_manifest, source_path = a.manifest, a.source_path

    generation_result = job_path.parent / "generation_result.json"
    if generation_result.is_file():
        job["generation_result"] = read_json(generation_result)

    dx, dy = (int(value) for value in padding_offset)
    try:
        normalized, raw_generation, info = _place_drawing(
            a, fit_to_mask=fit_to_mask, cut_to_mask=cut_to_mask, padding_offset=(dx, dy)
        )
    except FootprintRejected as exc:
        job["footprint_iou_raw"] = round(exc.footprint_iou, 4)
        job["footprint_iou"] = round(exc.footprint_iou, 4)
        # Only a first placement can fail the job. Re-placing an attempt that already produced
        # an image is an experiment -- toggling the warp on a level whose polygon fills the
        # canvas is refused by design -- and marking it failed threw away a good generation:
        # the next Enter could not accept it, because acceptance requires state 'generated'.
        if job.get("state") != LevelState.GENERATED.value:
            job["state"] = LevelState.FAILED.value
        atomic_write_json(job_path, job)
        append_event(
            root_path,
            "result_rejected",
            level_id=level_id,
            attempt=int(job["attempt"]),
            footprint_iou=job["footprint_iou"],
            reason=exc.reason,
        )
        raise
    job.update(info)

    drawn, colour_alignment = normalized, None
    if align_colours:
        normalized, colour_alignment = _align_drawing(
            a, drawn, raw_generation, method=colour_method, strength=colour_strength,
            reach=colour_reach, learn=colour_learn, regions_path=colour_regions,
        )
    fixes: list[dict[str, Any]] = []
    if colour_edits:
        from .colour_edits import apply_fixes, check_fixes, finished

        fixes = finished(check_fixes(read_json(Path(colour_edits)).get("fixes")))
        if fixes:
            from .colour_reference import ColourReference

            reference = ColourReference(root_path)
            normalized = apply_fixes(
                drawn, normalized, a.pending_mask, fixes,
                original=load_image(paths["dense_template"], "RGB"),
                table=lambda source: reference.fix_table(level_id, source),
            )

    _paste_padding(a, normalized, padding, feather)
    attempt_number = int(job["attempt"])
    attempt_dir = paths["root"] / "attempts" / f"attempt_{attempt_number:03d}"
    attempt_dir.mkdir(parents=True, exist_ok=True)
    raw_copy = attempt_dir / "generated.raw.png"
    if source_path != raw_copy:
        shutil.copy2(source_path, raw_copy)

    # One generation can be placed many times -- warp on or off, different feather widths --
    # and each is worth keeping: comparing them is the only way to tell whether a setting
    # helped, and a viewer handed the same path twice shows its cached copy.
    placement_path = _next_placement(
        attempt_dir,
        warped=bool(info.get("fit_to_mask")),
        colour_aligned=align_colours or bool(fixes),
    )
    normalized.save(placement_path)
    # One stable name for the newest version, whichever steps produced it. Everything that
    # just wants "the current image" reads this and never has to know how it was made.
    current_path = attempt_dir / "current.png"
    shutil.copy2(placement_path, current_path)

    job.update(
        {
            "state": LevelState.GENERATED.value,
            "ingested_at": utc_now(),
            "source_image": str(source_path),
            "raw_hash": sha256_file(source_path),
            "current_path": str(current_path),
            "placement_path": str(placement_path),
            "placement_feather": feather,
            "placement_padding": padding,
            "placement_fit_to_mask": fit_to_mask,
            "placement_cut_to_mask": cut_to_mask,
            "placement_align_colours": align_colours,
            "placement_colour_alignment": colour_alignment,
            "placement_colour_fixes": fixes,
            "placement_padding_offset": [dx, dy],
            "placement_hash": sha256_file(placement_path),
            "placement_blend": None,   # a Re-place starts again from the generation
        }
    )
    atomic_write_json(job_path, job)
    level_manifest.update(
        {
            "state": LevelState.GENERATED.value,
            "latest_candidate": str(current_path),
            "updated_at": utc_now(),
        }
    )
    atomic_write_json(paths["manifest"], level_manifest)
    run["levels"][level_id].update(
        {
            "state": LevelState.GENERATED.value,
            "latest_candidate": str(current_path),
            "updated_at": utc_now(),
        }
    )
    atomic_write_json(root_path / "run.json", run)
    append_event(
        root_path,
        "result_ingested",
        level_id=level_id,
        attempt=attempt_number,
        placement_hash=job["placement_hash"],
        footprint_iou=job["footprint_iou"],
        footprint_iou_raw=job["footprint_iou_raw"],
        rescale_applied=job["rescale_applied"],
    )
    should_accept = bool(auto_accept)
    if should_accept:
        return accept_result(root_path, level_id, attempt=attempt_number)
    return {
        "level_id": level_id,
        "attempt": attempt_number,
        "state": LevelState.GENERATED.value,
        # The numbered file, not the shared name: this is what a reviewer should open, so that
        # a re-place is always a path they have not seen before.
        # The numbered file, so a reviewer is handed a path nothing has cached.
        "placement_path": str(placement_path),
        "current_path": str(current_path),
        "padding_offset": [dx, dy],
    }


def record_blend(root: str | Path, level_id: str, attempt: int, picture: Image.Image,
                 record: dict[str, Any]) -> dict[str, Any]:
    """A blended picture (PLAN_seam_blend.md) as the attempt's newest placement, as a Re-place
    records one: numbered ``blend_NNN.png``, ``current.png``, job / manifest / run. ``record``:
    the blend's settings and the placement it started from, kept on the job."""
    root_path = Path(root).resolve()
    level_id = level_id.zfill(2)
    paths = level_paths(root_path, level_id)
    job_path, job = _job_for_attempt(paths, attempt)
    attempt_dir = paths["root"] / "attempts" / f"attempt_{int(job['attempt']):03d}"
    attempt_dir.mkdir(parents=True, exist_ok=True)
    placement_path = attempt_dir / f"blend_{len(sorted(attempt_dir.glob('blend_*.png'))) + 1:03d}.png"
    picture.save(placement_path)
    current_path = attempt_dir / "current.png"
    shutil.copy2(placement_path, current_path)
    job.update({
        "state": LevelState.GENERATED.value,
        "current_path": str(current_path),
        "placement_path": str(placement_path),
        "placement_hash": sha256_file(placement_path),
        "placement_blend": {**record, "at": utc_now()},
    })
    atomic_write_json(job_path, job)
    manifest = read_json(paths["manifest"])
    manifest.update({"state": LevelState.GENERATED.value, "latest_candidate": str(current_path),
                     "updated_at": utc_now()})
    atomic_write_json(paths["manifest"], manifest)
    run = read_json(root_path / "run.json")
    run["levels"][level_id].update({"state": LevelState.GENERATED.value, "latest_candidate": str(current_path),
                                    "updated_at": utc_now()})
    atomic_write_json(root_path / "run.json", run)
    append_event(root_path, "result_blended", level_id=level_id, attempt=int(job["attempt"]),
                 placement_hash=job["placement_hash"])
    return {"level_id": level_id, "attempt": int(job["attempt"]), "placement_path": str(placement_path)}


def unaccept_result(root: str | Path, level_id: str) -> dict[str, Any]:
    """Reopen an accepted level so it can be generated again.

    Acceptance is not just a flag: it publishes the level's pixels into its neighbours'
    padding. So undoing it has to clear the accepted state first and then rebuild the
    neighbours, which recompute their input from whichever levels are accepted at that
    moment -- with this one no longer among them, its contribution simply is not there.

    The attempts and job snapshots are left alone. They are the record of what was tried;
    only the claim that one of them is final goes away.
    """
    from .package_refresher import refresh_level, refresh_neighbors

    root_path = Path(root).resolve()
    run = read_json(root_path / "run.json")
    level_id = level_id.zfill(2)
    if level_id not in run["levels"]:
        raise KeyError(f"unknown level: {level_id}")
    if run["levels"][level_id].get("state") != LevelState.ACCEPTED.value:
        raise ValueError(
            f"level {level_id} is {run['levels'][level_id].get('state')!r}, not accepted"
        )

    paths = level_paths(root_path, level_id)
    manifest = read_json(paths["manifest"])
    attempt = manifest.get("accepted_attempt")
    accepted_path = paths["root"] / "accepted" / "image.png"
    if accepted_path.exists():
        accepted_path.unlink()

    dropped = ("accepted_image", "accepted_hash", "accepted_attempt", "acceptance_index")
    for key in dropped:
        manifest.pop(key, None)
        run["levels"][level_id].pop(key, None)
    manifest.update({"state": LevelState.GENERATED.value, "updated_at": utc_now()})
    run["levels"][level_id].update(
        {"state": LevelState.GENERATED.value, "updated_at": utc_now()}
    )
    atomic_write_json(paths["manifest"], manifest)
    atomic_write_json(root_path / "run.json", run)

    if attempt is not None:
        job_path = paths["root"] / "jobs" / f"attempt_{int(attempt):03d}" / "job.json"
        if job_path.is_file():
            job = read_json(job_path)
            job["state"] = LevelState.GENERATED.value
            atomic_write_json(job_path, job)

    append_event(root_path, "result_unaccepted", level_id=level_id, attempt=attempt)
    # Its own input first (this puts it back to READY so a new job can be created), then the
    # neighbours, which now rebuild without its pixels in their padding.
    refresh_level(root_path, level_id, force=True)
    refreshed = refresh_neighbors(root_path, level_id)
    return {
        "level_id": level_id,
        "state": read_json(root_path / "run.json")["levels"][level_id]["state"],
        "was_attempt": attempt,
        "refreshed_neighbors": refreshed,
    }


def accept_result(
    root: str | Path,
    level_id: str,
    *,
    attempt: int | None = None,
) -> dict[str, Any]:
    root_path = Path(root).resolve()
    run = read_json(root_path / "run.json")
    level_id = level_id.zfill(2)
    paths = level_paths(root_path, level_id)
    manifest = read_json(paths["manifest"])
    job_path, job = _job_for_attempt(paths, attempt)
    if job.get("state") != LevelState.GENERATED.value:
        raise ValueError(f"job must be generated before acceptance, got {job.get('state')!r}")
    candidate = Path(job["current_path"])
    accepted_path = paths["root"] / "accepted" / "image.png"
    accepted_path.parent.mkdir(parents=True, exist_ok=True)
    if accepted_path.exists() and not job.get("refine"):
        accepted_hash = sha256_file(accepted_path)
        candidate_hash = sha256_file(candidate)
        if accepted_hash != candidate_hash:
            raise ValueError("accepted image already exists with different content")
    else:
        # A refine attempt is a deliberate second pass over finished art, so it replaces
        # what is there rather than colliding with it.
        shutil.copy2(candidate, accepted_path)

    run["acceptance_counter"] = int(run.get("acceptance_counter", 0)) + 1
    acceptance_index = run["acceptance_counter"]
    job.update({"state": LevelState.ACCEPTED.value, "accepted_at": utc_now()})
    atomic_write_json(job_path, job)
    manifest.update(
        {
            "state": LevelState.ACCEPTED.value,
            "accepted_image": str(accepted_path),
            "accepted_hash": sha256_file(accepted_path),
            "accepted_attempt": int(job["attempt"]),
            "acceptance_index": acceptance_index,
            "updated_at": utc_now(),
        }
    )
    atomic_write_json(paths["manifest"], manifest)
    run["levels"][level_id].update(
        {
            "state": LevelState.ACCEPTED.value,
            "accepted_image": str(accepted_path),
            "accepted_hash": manifest["accepted_hash"],
            "accepted_attempt": int(job["attempt"]),
            "acceptance_index": acceptance_index,
            "updated_at": utc_now(),
        }
    )
    atomic_write_json(root_path / "run.json", run)
    append_event(
        root_path,
        "result_accepted",
        level_id=level_id,
        attempt=int(job["attempt"]),
        acceptance_index=acceptance_index,
    )

    from .package_refresher import refresh_neighbors

    refreshed = refresh_neighbors(root_path, level_id)
    return {
        "level_id": level_id,
        "attempt": int(job["attempt"]),
        "state": LevelState.ACCEPTED.value,
        "accepted_image": str(accepted_path),
        "refreshed_neighbors": refreshed,
    }
