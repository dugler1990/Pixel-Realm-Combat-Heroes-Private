from __future__ import annotations

import io
import json
import shutil
import tempfile
from pathlib import Path

import numpy as np
from PIL import Image

from .leonardo_api import (
    UPSCALE_MODEL,
    LeonardoApiError,
    generate_with_content_reference,
    generate_with_image_reference,
    is_v2_config,
    upscale_image,
)
from .openai_api import OpenAIApiError
from .openai_api import edit_image as openai_edit_image

Image.MAX_IMAGE_PIXELS = None


class ImageClientError(RuntimeError):
    pass


class ImageClient:
    def generate(
        self,
        prompt: str,
        input_images: list[str],
        output_path: str,
        mask: str | None = None,
        strengths: list[str] | None = None,
    ):
        """Generate or edit an image.

        ``mask`` is a path to the canonical ``pending_mask.png`` -- white means repaint.
        Each client converts to whatever its provider expects; the pipeline never does.
        Providers without a mask concept accept the argument and ignore it.
        ``strengths``: one reference strength per input image (Leonardo v2: LOW / MID / HIGH),
        else the config's ``reference_strength`` for all. Providers without it ignore it.
        """
        raise NotImplementedError


class CopyImageClient(ImageClient):
    """Local validation backend: copies source.png to painted.png.

    This proves the filesystem/TMX loop without requiring an image API key.
    """

    def generate(self, prompt: str, input_images: list[str], output_path: str, mask: str | None = None,
                 strengths: list[str] | None = None):
        if not input_images:
            raise ImageClientError("copy backend requires at least one input image")
        src = Path(input_images[0])
        if not src.exists():
            raise ImageClientError(f"input image does not exist: {src}")
        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(src, output)
        return {"provider": "copy", "output_path": str(output)}


class ManifestOnlyImageClient(ImageClient):
    """Dry-run backend: writes request JSON and does not produce images."""

    def generate(self, prompt: str, input_images: list[str], output_path: str, mask: str | None = None,
                 strengths: list[str] | None = None):
        request_path = Path(output_path).with_suffix(".request.json")
        request_path.parent.mkdir(parents=True, exist_ok=True)
        request_path.write_text(
            json.dumps(
                {
                    "prompt": prompt,
                    "input_images": input_images,
                    "mask": mask,
                    "output_path": output_path,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
        return {"provider": "manifest", "request_path": str(request_path), "output_path": output_path}


def _resample_filter():
    resampling = getattr(Image, "Resampling", Image)
    return getattr(resampling, "LANCZOS", Image.LANCZOS)


def _fit_gen_size(width: int, height: int, max_size: int) -> tuple[int, int]:
    max_size = max(64, int(max_size))
    scale = min(max_size / max(width, 1), max_size / max(height, 1), 1.0)
    out_w = max(64, int(round(width * scale)))
    out_h = max(64, int(round(height * scale)))
    out_w = max(64, out_w - (out_w % 8))
    out_h = max(64, out_h - (out_h % 8))
    return out_w, out_h


def _resolve_generation_size(config: dict, source_size: tuple[int, int]) -> tuple[int, int]:
    width = int(config.get("width") or 0)
    height = int(config.get("height") or 0)
    if width > 0 and height > 0:
        return width, height
    if is_v2_config(config):
        raise ImageClientError("Leonardo v2 config requires positive width and height")
    max_gen_size = int(config.get("max_gen_size", 1536))
    return _fit_gen_size(source_size[0], source_size[1], max_gen_size)


def prepare_reference_upload(
    image: Image.Image,
    *,
    target_size: tuple[int, int],
    max_upload_bytes: int,
    jpeg_quality: int = 90,
    min_jpeg_quality: int = 60,
) -> tuple[bytes, str]:
    """Return (file_bytes, extension) for Leonardo init-image upload (<= max_upload_bytes)."""
    image = image.convert("RGB")
    if image.size != target_size:
        image = image.resize(target_size, _resample_filter())

    quality = max(min_jpeg_quality, min(100, int(jpeg_quality)))
    while quality >= min_jpeg_quality:
        buffer = io.BytesIO()
        image.save(buffer, format="JPEG", quality=quality, optimize=True)
        payload = buffer.getvalue()
        if len(payload) <= max_upload_bytes:
            return payload, "jpg"
        quality -= 5

    raise ImageClientError(
        f"Could not compress reference image to <= {max_upload_bytes} bytes "
        f"at quality >= {min_jpeg_quality} for size {target_size[0]}x{target_size[1]}"
    )


class LeonardoImageClient(ImageClient):
    """Leonardo.Ai generation (v2 Nano Banana image reference or v1 content reference)."""

    def __init__(self, config: dict):
        self.config = dict(config)

    def generate(self, prompt: str, input_images: list[str], output_path: str, mask: str | None = None,
                 strengths: list[str] | None = None):
        # Leonardo v2 image_reference has no mask concept; accepted and ignored.
        if not input_images:
            raise ImageClientError("leonardo backend requires at least one input image")
        sources = [Path(path) for path in input_images]
        for src in sources:
            if not src.exists():
                raise ImageClientError(f"input image does not exist: {src}")

        output = Path(output_path)
        output.parent.mkdir(parents=True, exist_ok=True)
        if str(self.config.get("model") or "") == UPSCALE_MODEL:
            return self._upscale(sources[0], output)
        preserve_native = bool(self.config.get("preserve_native_resolution", True))
        target_size = self.config.get("target_output_size")
        upscale_to = None
        if target_size and not preserve_native:
            upscale_to = (int(target_size[0]), int(target_size[1]))

        with Image.open(sources[0]) as primary:
            gen_w, gen_h = _resolve_generation_size(self.config, primary.size)

        temp_paths: list[Path] = []
        try:
            if is_v2_config(self.config):
                max_upload_bytes = int(self.config.get("max_upload_bytes", 10 * 1024 * 1024))
                jpeg_quality = int(self.config.get("reference_jpeg_quality", 90))
                for src in sources:
                    with Image.open(src) as image:
                        image = image.convert("RGBA")
                        payload, extension = prepare_reference_upload(
                            image,
                            target_size=(gen_w, gen_h),
                            max_upload_bytes=max_upload_bytes,
                            jpeg_quality=jpeg_quality,
                        )
                    with tempfile.NamedTemporaryFile(suffix=f".{extension}", delete=False) as tmp:
                        temp_path = Path(tmp.name)
                    temp_path.write_bytes(payload)
                    temp_paths.append(temp_path)
                try:
                    result = generate_with_image_reference(
                        prompt=prompt,
                        input_images=temp_paths,
                        output_path=output,
                        width=gen_w,
                        height=gen_h,
                        config=self.config,
                        strengths=strengths,
                    )
                except LeonardoApiError as exc:
                    raise ImageClientError(str(exc)) from exc
            else:
                # v1 content reference still uses a single primary image.
                with Image.open(sources[0]) as image:
                    image = image.convert("RGBA")
                    if (gen_w, gen_h) != image.size:
                        if gen_w <= image.width and gen_h <= image.height:
                            thumb = image.copy()
                            thumb.thumbnail((gen_w, gen_h), _resample_filter())
                            image = thumb
                        else:
                            image = image.resize((gen_w, gen_h), _resample_filter())
                    with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
                        temp_path = Path(tmp.name)
                    image.save(temp_path)
                    temp_paths.append(temp_path)
                try:
                    result = generate_with_content_reference(
                        prompt=prompt,
                        input_image=temp_paths[0],
                        output_path=output,
                        width=gen_w,
                        height=gen_h,
                        config=self.config,
                    )
                except LeonardoApiError as exc:
                    raise ImageClientError(str(exc)) from exc

            if upscale_to and upscale_to != (gen_w, gen_h):
                if not bool(self.config.get("skip_output_upscale", False)):
                    with Image.open(output) as generated:
                        generated.convert("RGBA").resize(upscale_to, _resample_filter()).save(output)
                    result["upscaled_to"] = list(upscale_to)
                else:
                    result["native_output_path"] = str(output)
                    result["target_full_size"] = list(upscale_to)
            result["generation_size"] = [gen_w, gen_h]
            result["reference_count"] = len(temp_paths)
            return result
        finally:
            for temp_path in temp_paths:
                temp_path.unlink(missing_ok=True)


    def _upscale(self, source: Path, output: Path) -> dict:
        """Pro Upscaler Creative on the job's input canvas C (only ``input_images[0]``: a retry's
        previous attempt is not sent). C is shrunk to C / (F x k), sent as PNG, and must come back
        at exactly C / k; with k > 1 it is enlarged to C. The file written is always C. No prompt,
        no mask (ingest cuts to the generation mask)."""
        factor = int(self.config.get("upscale_factor") or 0)
        divisor = int(self.config.get("detail_divisor") or 1)
        with Image.open(source) as opened:
            canvas = opened.size
            image = opened.convert("RGB")
        width = int(self.config.get("width") or canvas[0])
        height = int(self.config.get("height") or canvas[1])
        if (width, height) != canvas:
            raise ImageClientError(f"configured size {width}x{height} does not match input {canvas[0]}x{canvas[1]}")
        step = factor * divisor
        if step <= 0 or width % step or height % step:
            raise ImageClientError(f"canvas {width}x{height} is not a whole multiple of factor {factor} x {divisor}")
        sent = (width // step, height // step)
        expected = (width // divisor, height // divisor)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            sent_path = Path(tmp.name)
        try:
            image.resize(sent, _resample_filter()).save(sent_path)
            try:
                result = upscale_image(input_image=sent_path, output_path=output, factor=factor,
                                       creativity=str(self.config.get("creativity") or "low"),
                                       config=self.config)
            except LeonardoApiError as exc:
                raise ImageClientError(str(exc)) from exc
        finally:
            sent_path.unlink(missing_ok=True)
        # Leonardo sends JPEG bytes; the attempt's file is written as a real PNG.
        with Image.open(output) as returned:
            got = returned.size
            if got != expected:
                raise ImageClientError(
                    f"Leonardo returned {got[0]}x{got[1]}, expected {expected[0]}x{expected[1]} "
                    f"({sent[0]}x{sent[1]} x{factor})")
            picture = returned.convert("RGB")
        if divisor > 1:
            picture = picture.resize((width, height), _resample_filter())
        picture.save(output, format="PNG")
        result.update({"returned_size_leonardo": list(got), "detail_divisor": divisor,
                       "generation_size": [width, height]})
        return result


class OpenAIImageClient(ImageClient):
    """OpenAI Images edits (gpt-image-2): image plus mask, repaint where transparent."""

    def __init__(self, config: dict):
        self.config = dict(config)

    def generate(self, prompt: str, input_images: list[str], output_path: str, mask: str | None = None,
                 strengths: list[str] | None = None):
        if not input_images:
            raise ImageClientError("openai backend requires at least one input image")
        sources = [Path(path) for path in input_images]
        for src in sources:
            if not src.exists():
                raise ImageClientError(f"input image does not exist: {src}")

        output = Path(output_path)
        with Image.open(sources[0]) as primary:
            width, height = primary.size
        gen_w = int(self.config.get("width") or width)
        gen_h = int(self.config.get("height") or height)
        if (gen_w, gen_h) != (width, height):
            raise ImageClientError(
                f"configured size {gen_w}x{gen_h} does not match input {width}x{height}; "
                "the edits endpoint returns the input's dimensions, so these must agree"
            )

        temp_paths: list[Path] = []
        try:
            mask_path = None
            if mask:
                mask_path = self._alpha_mask(Path(mask), (width, height))
                temp_paths.append(mask_path)
            try:
                return openai_edit_image(
                    prompt=prompt,
                    input_images=sources,
                    mask=mask_path,
                    output_path=output,
                    width=gen_w,
                    height=gen_h,
                    config=self.config,
                )
            except OpenAIApiError as exc:
                raise ImageClientError(str(exc)) from exc
        finally:
            for path in temp_paths:
                path.unlink(missing_ok=True)

    @staticmethod
    def _alpha_mask(pending_mask: Path, size: tuple[int, int]) -> Path:
        """Canonical white-means-repaint -> the alpha polarity gpt-image-2 actually obeys.

        OPAQUE is the region the model repaints; transparent is left alone. That is the
        reverse of what OpenAI's own guide says ("transparent areas indicate where the image
        should be edited"), so it was measured rather than assumed -- two identical calls on
        level 02, one image, differing only in polarity:

            alpha 0 over the polygon (what the docs describe)   painted 100% of the canvas,
                                                                footprint IoU 0.305
            alpha 255 over the polygon (this)                   painted 31.1%, IoU 0.970,
                                                                detail inside the polygon
                                                                29.1 -> 334.9, everything
                                                                outside 98.2% untouched

        Sending it the documented way told the model to repaint everything except the level,
        which is exactly what it did, on every masked call this pipeline ever made.
        """
        with Image.open(pending_mask) as opened:
            editable = np.asarray(opened.convert("L")) > 0
        if (editable.shape[1], editable.shape[0]) != size:
            raise ImageClientError(
                f"mask {editable.shape[1]}x{editable.shape[0]} does not match image "
                f"{size[0]}x{size[1]}"
            )
        if not editable.any():
            raise ImageClientError(f"mask {pending_mask} has no editable area")
        rgba = np.zeros((*editable.shape, 4), dtype=np.uint8)
        rgba[..., :3] = 255
        rgba[..., 3] = np.where(editable, 255, 0).astype(np.uint8)
        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            path = Path(tmp.name)
        Image.fromarray(rgba, mode="RGBA").save(path)
        return path


def output_matches_source_size(output_path: str | Path, source_path: str | Path) -> bool:
    """True when both files exist and share pixel size. OSError or missing → False."""
    output = Path(output_path)
    source = Path(source_path)
    if not output.exists() or not source.exists():
        return False
    try:
        with Image.open(output) as output_image, Image.open(source) as source_image:
            return output_image.size == source_image.size
    except OSError:
        return False


def make_image_client(config: dict):
    provider = str(config.get("provider") or "copy").strip().lower()
    if provider == "copy":
        return CopyImageClient()
    if provider in {"manifest", "dry_run", "dry-run"}:
        return ManifestOnlyImageClient()
    if provider == "leonardo":
        return LeonardoImageClient(config)
    if provider == "openai":
        return OpenAIImageClient(config)
    raise ImageClientError(
        f"Unknown image provider {provider!r}. Supported providers: copy, manifest, leonardo, openai."
    )


def generate_painted_chunks(context_manifest: dict, image_config: dict):
    client = make_image_client(image_config)
    preserve_existing = bool(image_config.get("preserve_existing", False))
    results = []
    for pack in context_manifest.get("packs", []):
        context_dir = Path(pack["context_dir"])
        prompt = Path(pack["prompt_path"]).read_text(encoding="utf-8")
        output_path = Path(pack["painted_image"])
        refs = pack.get("references", {})
        source_ref = refs.get("source")
        if preserve_existing and output_path.exists() and (
            not source_ref
            or not Path(source_ref).exists()
            or output_matches_source_size(output_path, source_ref)
        ):
            result_path = context_dir / "image_result.json"
            if result_path.exists():
                try:
                    result = json.loads(result_path.read_text(encoding="utf-8"))
                except json.JSONDecodeError:
                    result = {}
            else:
                result = {}
            result.setdefault("provider", "preserve_existing")
            result.setdefault("output_path", str(output_path))
            result["preserved"] = True
            result["chunk_id"] = pack["chunk_id"]
            results.append(result)
            result_path.write_text(json.dumps(result, indent=2), encoding="utf-8")
            continue
        input_images = []
        for key in ("source", "world_map_reference", "region_reference", "asset_contact_sheet"):
            value = refs.get(key)
            if value and Path(value).exists():
                input_images.append(value)
        result = client.generate(prompt, input_images, str(output_path))
        result["chunk_id"] = pack["chunk_id"]
        results.append(result)
        (context_dir / "image_result.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return {"results": results}
