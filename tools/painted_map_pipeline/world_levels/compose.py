"""Custom per-level composition pass.

A hand-authored creative generation that re-composes a sub-level's accepted art to establish
the level's identity (open desert, a set of pyramids, ruins, ...) BEFORE it is upscaled and
diced into a fine grid. Unlike the grid detail pass, this pass is *allowed to add and reshape*
features; the grid pass later preserves whatever this produces and only adds resolution.

Reuses the existing gpt-image-2 call (``openai_api.edit_image``); keeps numbered attempts and
an accept step, mirroring the generation pipeline. The prompt is a hand-authored file, one per
custom level.

Two player-scale helpers, both via ``_composite_players``:
- **input anchor** (``player_px`` set): unmarked player-sized figures composited onto the input
  so the model sizes features to what it can *see*, not to a text px number.
- **review overlay** (always): the finished output gets a copy with marked player figures
  (``composed_with_player.png``) so the scale is instantly judgeable.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

from ..image_client import OpenAIImageClient
from ..openai_api import edit_image
from .checks import FOOTPRINT_OVERLAY_DIRECTIVE, FOOTPRINT_OVERLAY_NOTE, footprint, footprint_overlay
from .footprint import painted
from .retry import shape_retry
from .state_store import atomic_write_json, read_json

# Same floor the level pass uses when the run does not set ``execution.rescale_below_iou``.
_DEFAULT_MIN_IOU = 0.9
# Attachments show a large-scale error, not detail (job_builder.ATTACHMENT_THUMBNAIL).
_ATTACHMENT_PX = 1536

_DEFAULT_PLAYER_SPRITE = Path("image_assets/barbwalk/0.png")
_REVIEW_PLAYER_PX = 8  # "the appropriate size we decided" for the review overlay, for now
_SCALE_REFERENCE_NOTE = (
    "Scattered across the map are several small human figures, each drawn in bright magenta, "
    "ringed with a magenta outline, and captioned with an '8px player' label. Every one of "
    "those marked figures is the PLAYER at its true height of EXACTLY 8 PIXELS -- that 8-pixel "
    "height sets the scale for the whole map. Wherever a bright magenta outlined figure "
    "appears, keep a human there at exactly 8 pixels tall; size every landmark and "
    "feature relative to it. You may drop the magenta colour, ring and label, but "
    "the human stays exactly 8 pixels."
)


def _next_attempt(composed_dir: Path) -> int:
    numbers = [
        int(path.name.split("_")[-1])
        for path in composed_dir.glob("attempt_*")
        if path.name.split("_")[-1].isdigit()
    ]
    return (max(numbers) + 1) if numbers else 1


def _composite_players(
    source: Path,
    dest: Path,
    sprite: Path,
    player_px: int,
    count: int,
    *,
    mark: bool = False,
    label: str | None = None,
    bright: bool = False,
    label_all: bool = False,
) -> None:
    """Composite ``count`` player-sized figures onto a copy of ``source`` (feet on non-black
    ground), deterministic placement. ``bright`` tints each figure magenta so it is
    unmistakable, ``mark`` rings each, ``label`` captions (the first, or all with
    ``label_all``) -- used both for the model-facing input anchor (all on) and the review
    overlay (mark + one label)."""
    art = Image.open(source).convert("RGBA")
    width, height = art.size
    land = np.asarray(art)[..., :3].sum(axis=2) > 40
    with Image.open(sprite) as raw:
        barb = raw.convert("RGBA")
    alpha = np.asarray(barb)[..., 3] > 10
    ys, xs = np.where(alpha)
    barb = barb.crop((int(xs.min()), int(ys.min()), int(xs.max()) + 1, int(ys.max()) + 1))
    w = max(1, round(barb.width * player_px / barb.height))
    stamp = barb.resize((w, player_px))
    if bright:
        pix = np.asarray(stamp).copy()
        opaque = pix[..., 3] > 10
        pix[opaque, 0], pix[opaque, 1], pix[opaque, 2] = 255, 0, 255  # bright magenta figure
        stamp = Image.fromarray(pix, "RGBA")
    draw = ImageDraw.Draw(art) if (mark or label) else None
    rng = np.random.default_rng(0)
    placed = tries = 0
    positions: list[tuple[int, int, int]] = []
    while placed < count and tries < 4000:
        tries += 1
        x = int(rng.integers(0, max(1, width - w)))
        y = int(rng.integers(0, max(1, height - player_px)))
        if not land[min(y + player_px - 1, height - 1), min(x + w // 2, width - 1)]:
            continue
        art.alpha_composite(stamp, (x, y))
        if draw is not None and mark:
            draw.ellipse([x - 6, y - 6, x + w + 6, y + player_px + 6], outline=(255, 0, 255, 255), width=2)
        positions.append((x, y, w))
        placed += 1
    if draw is not None and label and positions:
        for x, y, fw in (positions if label_all else positions[:1]):
            tx, ty = x + fw + 8, y - 5
            draw.rectangle([tx - 2, ty - 2, tx + 8 * len(label) + 6, ty + 15], fill=(0, 0, 0, 230))
            draw.text((tx, ty), label, fill=(255, 0, 255, 255))
    art.convert("RGB").save(dest)


def shape_mask(accepted: Path) -> Image.Image:
    """The level's shape: every painted pixel of its accepted art (dark enclosed by paint counts,
    ``footprint.painted``). What a compose must cover exactly."""
    with Image.open(accepted) as img:
        inside = painted(img.convert("RGB"))
    return Image.fromarray((inside * 255).astype(np.uint8))


def cut_to_shape(raw: Path, shape: Image.Image, dest: Path) -> None:
    """The return with everything outside the level's shape set to black: the frame
    renderer's cut (``Image.composite`` with the generation mask)."""
    with Image.open(raw) as opened:
        image = opened.convert("RGB")
    if image.size != shape.size:
        image = image.resize(shape.size, Image.Resampling.LANCZOS)
    Image.composite(image, Image.new("RGB", image.size, (0, 0, 0)), shape).save(dest)


def check_composition(root: Path, level_id: str, attempt: int) -> dict[str, Any]:
    """Footprint IoU of one attempt against the accepted art's shape, plus the shape-error
    overlay (``footprint_overlay.png``, the image `r1` sends). Same check and threshold as the
    level pass. Written to ``check.json`` beside the attempt."""
    root = Path(root)
    level_dir = root / "levels" / level_id
    attempt_dir = level_dir / "composed" / f"attempt_{int(attempt):03d}"
    mask = shape_mask(level_dir / "accepted" / "image.png")
    with Image.open(attempt_dir / "composed.png") as opened:
        image = opened.convert("RGB")
    if image.size != mask.size:
        image = image.resize(mask.size, Image.Resampling.LANCZOS)
    resolved = root / "config.resolved.json"
    execution = read_json(resolved).get("execution", {}) if resolved.is_file() else {}
    minimum = float(execution.get("rescale_below_iou") or _DEFAULT_MIN_IOU)
    overlay = attempt_dir / "footprint_overlay.png"
    footprint_overlay(image, mask, enclosed_is_art=True).save(overlay)
    report = {
        **footprint(image, mask, minimum=minimum, enclosed_is_art=True),
        "attempt": int(attempt),
        "overlay_path": str(overlay),
    }
    raw = attempt_dir / "composed.raw.png"
    if raw.is_file():
        # What the model returned before the cut: how far it spilled, for the record.
        with Image.open(raw) as opened:
            returned = opened.convert("RGB")
        if returned.size == mask.size:
            report["raw_iou"] = footprint(returned, mask, minimum=minimum, enclosed_is_art=True)["iou"]
    atomic_write_json(attempt_dir / "check.json", report)
    return report


def _thumb(source: Path, dest: Path) -> Path:
    with Image.open(source) as opened:
        image = opened.convert("RGB")
    image.thumbnail((_ATTACHMENT_PX, _ATTACHMENT_PX))
    image.save(dest)
    return dest


def _retry_parts(
    attempt_dir: Path,
    previous_dir: Path,
    reason: str,
    r1: bool,
    image: Path | None,
    note: str,
) -> tuple[list[Path], list[str]]:
    """Images and prompt lines for a retry: the level pass's construction
    (``job_builder._with_retry_context``) on a compose attempt. Image 1 stays the input."""
    images: list[Path] = []
    lines: list[str] = []
    previous = attempt_dir / "previous_attempt.png"
    shutil.copy2(previous_dir / "composed.png", previous)
    images.append(previous)
    reason = reason.strip()
    if reason:
        (previous_dir / "rejection.txt").write_text(reason + "\n", encoding="utf-8")
    lines.append(f"Image {len(images) + 1} is your previous attempt. It was rejected"
                 + (" because:" if reason else "."))
    if reason:
        lines.append(reason)
    if r1:
        overlay = previous_dir / "footprint_overlay.png"
        if not overlay.is_file():
            raise FileNotFoundError(f"no shape overlay for {previous_dir.name}: check it first")
        _, _, text = shape_retry("r1", overlay, FOOTPRINT_OVERLAY_NOTE, FOOTPRINT_OVERLAY_DIRECTIVE)
        images.append(_thumb(overlay, attempt_dir / "shape_error.png"))
        lines.append(f"Image {len(images) + 1}: {text}")
    if image is not None:
        image = Path(image)
        if not image.is_file():
            raise FileNotFoundError(f"no such image: {image}")
        images.append(_thumb(image, attempt_dir / f"attached_{image.stem}.png"))
        lines.append(f"Image {len(images) + 1}: {note.strip()}" if note.strip()
                     else f"Image {len(images) + 1} is attached for this retry.")
    lines += [
        "",
        "Try again from the same inputs, using your most recent attempt as the starting",
        "point, and fix everything named above. Everything else about it was right; change",
        "nothing else.",
    ]
    return images, [line.encode("ascii", "ignore").decode("ascii") for line in lines]


def compose_level(
    root: Path,
    level_id: str,
    prompt_path: Path,
    *,
    player_px: int | None = None,
    player_sprite: Path | None = None,
    player_count: int = 6,
    generation: dict[str, Any] | None = None,
    retry: bool = False,
    retry_reason: str = "",
    r1: bool = False,
    retry_image: Path | None = None,
    retry_note: str = "",
) -> dict[str, Any]:
    """Re-compose ``levels/<id>/accepted/image.png`` per the prompt file and write a new
    ``composed/attempt_NNN/{composed.png, prompt.txt, composed_with_player.png}``. Generates at
    the accepted art's own size. The call uses the run's ``config.json`` ``generation`` block,
    with ``generation`` laid over it for this call only. The file is not rewritten. With
    ``player_px`` set, a scale-anchored copy of the input (``input_stamped.png``) is what gets
    sent; the review overlay is always produced."""
    root = Path(root)
    accepted = root / "levels" / level_id / "accepted" / "image.png"
    if not accepted.is_file():
        raise ValueError(f"level {level_id} has no accepted image to compose from ({accepted})")
    prompt = Path(prompt_path).read_text(encoding="utf-8").strip()
    config_path = root / "config.json"
    stored = read_json(config_path).get("generation") or {} if config_path.is_file() else {}
    merged = {**stored, **generation} if generation else stored
    sprite = Path(player_sprite) if player_sprite else _DEFAULT_PLAYER_SPRITE

    with Image.open(accepted) as img:
        width, height = img.size

    composed_dir = root / "levels" / level_id / "composed"
    attempt = _next_attempt(composed_dir)
    # The newest attempt that produced an image: a failed call (no credit, timeout) leaves a
    # folder with no composed.png, which must not block the retry after it.
    finished = sorted(composed_dir.glob("attempt_*/composed.png"))
    previous_dir = finished[-1].parent if finished else composed_dir / "attempt_000"
    if retry and not finished:
        raise ValueError(f"level {level_id} has no attempt to retry from")
    attempt_dir = composed_dir / f"attempt_{attempt:03d}"
    attempt_dir.mkdir(parents=True, exist_ok=True)

    input_image = accepted
    if player_px:
        input_image = attempt_dir / "input_stamped.png"
        _composite_players(
            accepted, input_image, sprite, player_px, player_count,
            mark=True, label=f"{player_px}px player", bright=True, label_all=True,
        )
        prompt = f"{prompt}\n\n{_SCALE_REFERENCE_NOTE.replace('8', str(player_px))}"

    extra: list[Path] = []
    if retry:
        extra, lines = _retry_parts(attempt_dir, previous_dir, retry_reason, r1,
                                    retry_image, retry_note)
        prompt = "\n".join([prompt.rstrip(), "", *lines])

    output_path = attempt_dir / "composed.png"
    raw_path = attempt_dir / "composed.raw.png"
    (attempt_dir / "prompt.txt").write_text(prompt + "\n", encoding="utf-8")

    # The level's shape, used twice like the level pass: sent as the edit mask (white = repaint,
    # converted to the polarity gpt-image-2 obeys by the client's own converter), then the
    # return is cut to it, so nothing outside the shape survives whatever the model did.
    shape = shape_mask(accepted)
    api_mask = attempt_dir / "api_mask.png"
    shape.save(api_mask)
    alpha = attempt_dir / "api_mask_alpha.png"
    shutil.move(str(OpenAIImageClient._alpha_mask(api_mask, (width, height))), alpha)

    edit_image(
        prompt=prompt,
        input_images=[input_image, *extra],
        mask=alpha,
        output_path=raw_path,
        width=width,
        height=height,
        config=merged,
    )
    cut_to_shape(raw_path, shape, output_path)

    review_path = write_player_overlay(output_path, sprite, player_px or _REVIEW_PLAYER_PX)
    check = check_composition(root, level_id, attempt)
    return {
        "level_id": level_id,
        "attempt": attempt,
        "check": check,
        "prompt_path": str(prompt_path),
        "input_path": str(input_image),
        "composed_path": str(output_path),
        "review_path": str(review_path) if review_path else None,
    }


def write_player_overlay(composed_path: Path, sprite: Path, player_px: int, count: int = 5) -> Path | None:
    """Write ``composed_with_player.png`` beside a composed output: the finished art with a few
    marked player-sized figures, so the scale is judgeable at a glance. Best-effort (skips if the
    sprite is missing)."""
    composed_path = Path(composed_path)
    sprite = Path(sprite)
    if not sprite.is_file():
        return None
    dest = composed_path.parent / "composed_with_player.png"
    _composite_players(
        composed_path, dest, sprite, player_px, count, mark=True, label=f"player {player_px}px"
    )
    return dest


def accept_composition(root: Path, level_id: str, attempt: int) -> dict[str, Any]:
    """Promote a chosen composed attempt to the design-locked ``composed/composed.png``."""
    root = Path(root)
    composed_dir = root / "levels" / level_id / "composed"
    source = composed_dir / f"attempt_{int(attempt):03d}" / "composed.png"
    if not source.is_file():
        raise ValueError(f"no composed attempt {attempt} for level {level_id} ({source})")
    destination = composed_dir / "composed.png"
    shutil.copy2(source, destination)
    return {"level_id": level_id, "attempt": int(attempt), "composed_path": str(destination)}
