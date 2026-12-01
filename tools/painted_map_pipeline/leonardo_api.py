"""Minimal Leonardo.Ai REST client (stdlib only)."""

from __future__ import annotations

import json
import mimetypes
import time
import uuid
from pathlib import Path
from urllib import error, parse, request

from .api_common import api_key

DEFAULT_V1_BASE_URL = "https://cloud.leonardo.ai/api/rest/v1"
DEFAULT_V2_BASE_URL = "https://cloud.leonardo.ai/api/rest/v2"
LUCID_ORIGIN_MODEL_ID = "7b592283-e8a7-4c5a-9ba6-d18c31f258b9"
CONTENT_REFERENCE_PREPROCESSOR_ID = 430
DEFAULT_NANO_BANANA_2_MODEL = "nano-banana-2"
# Pro Upscaler Creative. Limits as tested and documented (2026-12-01): factor 5 was refused;
# the returned picture may be at most 105 million px, no edge limit.
UPSCALE_MODEL = "aurora-upscaler-creative"
UPSCALE_FACTORS = (2, 3, 4, 6, 8)
UPSCALE_MAX_PIXELS = 105_000_000
UPSCALE_CREATIVITY = ("low", "mid", "high")
TESTED_CREATIVITY = "low"  # every upscaler test used low (2026-12-01): the default everywhere


class LeonardoApiError(RuntimeError):
    pass


def _api_key(config: dict) -> str:
    return api_key(config, default_env="LEONARDO_API_KEY", error_cls=LeonardoApiError)


def is_v2_config(config: dict) -> bool:
    if str(config.get("api_version") or "").strip().lower() == "v2":
        return True
    if config.get("model"):
        return True
    base = str(config.get("base_url") or "").rstrip("/")
    return base.endswith("/v2")


def _v1_base_url(config: dict) -> str:
    for key in ("upload_base_url", "poll_base_url"):
        value = config.get(key)
        if value:
            return str(value).rstrip("/")
    base = str(config.get("base_url") or DEFAULT_V1_BASE_URL).rstrip("/")
    if base.endswith("/v2"):
        return DEFAULT_V1_BASE_URL
    return base


def _generation_base_url(config: dict) -> str:
    if is_v2_config(config):
        base = str(config.get("base_url") or DEFAULT_V2_BASE_URL).rstrip("/")
        if base.endswith("/v1"):
            return DEFAULT_V2_BASE_URL
        return base
    return _v1_base_url(config)


def _request_json(method: str, url: str, api_key: str, payload: dict | None = None, timeout: float = 120):
    headers = {
        "accept": "application/json",
        "authorization": f"Bearer {api_key}",
    }
    data = None
    if payload is not None:
        headers["content-type"] = "application/json"
        data = json.dumps(payload).encode("utf-8")
    req = request.Request(url, data=data, headers=headers, method=method)
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            body = resp.read().decode("utf-8")
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise LeonardoApiError(f"Leonardo API {method} {url} failed ({exc.code}): {detail}") from exc
    except error.URLError as exc:
        raise LeonardoApiError(f"Leonardo API {method} {url} failed: {exc}") from exc
    if not body.strip():
        return {}
    try:
        return json.loads(body)
    except json.JSONDecodeError as exc:
        raise LeonardoApiError(f"Invalid JSON from Leonardo API: {body[:500]}") from exc


def _multipart_upload(url: str, fields: dict, file_field: str, file_path: Path, timeout: float = 120):
    boundary = f"----LeonardoBoundary{uuid.uuid4().hex}"
    body_parts: list[bytes] = []

    for key, value in fields.items():
        body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
        body_parts.append(f'Content-Disposition: form-data; name="{key}"\r\n\r\n'.encode("utf-8"))
        body_parts.append(str(value).encode("utf-8"))
        body_parts.append(b"\r\n")

    mime = mimetypes.guess_type(str(file_path))[0] or "application/octet-stream"
    file_bytes = file_path.read_bytes()
    body_parts.append(f"--{boundary}\r\n".encode("utf-8"))
    body_parts.append(
        f'Content-Disposition: form-data; name="{file_field}"; filename="{file_path.name}"\r\n'.encode(
            "utf-8"
        )
    )
    body_parts.append(f"Content-Type: {mime}\r\n\r\n".encode("utf-8"))
    body_parts.append(file_bytes)
    body_parts.append(b"\r\n")
    body_parts.append(f"--{boundary}--\r\n".encode("utf-8"))
    body = b"".join(body_parts)

    req = request.Request(
        url,
        data=body,
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            resp.read()
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise LeonardoApiError(f"Presigned upload failed ({exc.code}): {detail}") from exc
    except error.URLError as exc:
        raise LeonardoApiError(f"Presigned upload failed: {exc}") from exc


def upload_init_image(image_path: Path, config: dict) -> str:
    api_key = _api_key(config)
    base = _v1_base_url(config)
    extension = image_path.suffix.lstrip(".").lower() or "png"
    payload = {"extension": extension}
    result = _request_json("POST", f"{base}/init-image", api_key, payload)
    upload = result.get("uploadInitImage") or result.get("upload_init_image")
    if not upload:
        raise LeonardoApiError(f"Unexpected init-image response: {result}")

    image_id = upload.get("id")
    upload_url = upload.get("url")
    raw_fields = upload.get("fields")
    if not image_id or not upload_url or raw_fields is None:
        raise LeonardoApiError(f"Incomplete init-image response: {upload}")

    if isinstance(raw_fields, str):
        fields = json.loads(raw_fields)
    else:
        fields = dict(raw_fields)

    _multipart_upload(upload_url, fields, "file", image_path)
    return str(image_id)


def create_generation(
    *,
    prompt: str,
    width: int,
    height: int,
    init_image_id: str,
    config: dict,
) -> str:
    api_key = _api_key(config)
    base = _generation_base_url(config)
    model_id = str(config.get("model_id") or LUCID_ORIGIN_MODEL_ID)
    preprocessor_id = int(config.get("preprocessor_id", CONTENT_REFERENCE_PREPROCESSOR_ID))
    strength_type = str(config.get("strength_type") or "High")

    payload = {
        "prompt": prompt,
        "width": int(width),
        "height": int(height),
        "modelId": model_id,
        "num_images": 1,
        "controlnets": [
            {
                "initImageId": init_image_id,
                "initImageType": "UPLOADED",
                "preprocessorId": preprocessor_id,
                "strengthType": strength_type,
            }
        ],
    }
    result = _request_json("POST", f"{base}/generations", api_key, payload)
    generation_id = _extract_generation_id(result)
    if not generation_id:
        raise LeonardoApiError(f"Unexpected generation response: {result}")
    return str(generation_id)


def get_generation(generation_id: str, config: dict) -> dict:
    api_key = _api_key(config)
    base = _v1_base_url(config)
    return _request_json("GET", f"{base}/generations/{generation_id}", api_key)


def create_v2_generation(
    *,
    prompt: str,
    width: int,
    height: int,
    init_image_ids: list[str],
    config: dict,
    capture: dict | None = None,
    strengths: list[str] | None = None,
) -> str:
    """`strengths`: one image-reference strength per init image (LOW / MID / HIGH); default the config's
    ``reference_strength`` for every image."""
    api_key = _api_key(config)
    base = _generation_base_url(config)
    model = str(config.get("model") or DEFAULT_NANO_BANANA_2_MODEL)
    reference_strength = str(config.get("reference_strength") or "HIGH").upper()
    prompt_enhance = str(config.get("prompt_enhance") or "OFF").upper()
    style_ids = list(config.get("style_ids") or [])
    seed = config.get("seed")
    quality = config.get("quality")
    # GPT Image 2 rejects reference strength; keep strength for Banana / GPT 1.5.
    supports_reference_strength = model not in {"gpt-image-2"}
    if not init_image_ids:
        raise LeonardoApiError("v2 generation requires at least one init image id")
    # Pre-flight: catch an unsupported generation size here rather than paying a round trip
    # to be told "VALIDATION_ERROR" with no detail.
    if int(width) % 8 or int(height) % 8:
        raise LeonardoApiError(
            f"Leonardo generation size {width}x{height} is not a multiple of 8; "
            f"the known-good size for this pipeline is 5056x3392"
        )

    if strengths is not None and len(strengths) != len(init_image_ids):
        raise LeonardoApiError(f"{len(strengths)} strengths for {len(init_image_ids)} reference images")
    image_refs = []
    for i, image_id in enumerate(init_image_ids):
        entry: dict = {"image": {"id": image_id, "type": "UPLOADED"}}
        if supports_reference_strength:
            entry["strength"] = str(strengths[i]).upper() if strengths is not None else reference_strength
        image_refs.append(entry)

    parameters: dict = {
        "width": int(width),
        "height": int(height),
        "prompt": prompt,
        "quantity": int(config.get("quantity", 1)),
        "prompt_enhance": prompt_enhance,
        "guidances": {"image_reference": image_refs},
    }
    if style_ids and model not in {"gpt-image-2"}:
        parameters["style_ids"] = style_ids
    if quality is not None and model.startswith("gpt-image-"):
        parameters["quality"] = str(quality).upper()
    if seed is not None:
        parameters["seed"] = int(seed)

    payload = {
        "model": model,
        "parameters": parameters,
        "public": bool(config.get("public", False)),
    }
    if capture is not None:
        capture["request"] = json.loads(json.dumps(payload))
    result = _request_json("POST", f"{base}/generations", api_key, payload)
    if capture is not None:
        capture["create_response"] = result
    generation_id = _extract_generation_id(result)
    if not generation_id:
        raise LeonardoApiError(_readable_api_error(result, width, height, model))
    return str(generation_id)


def _readable_api_error(result, width: int, height: int, model: str) -> str:
    """One human line instead of a raw GraphQL error dump. Leonardo answers a rejected
    request with a nested envelope whose only useful parts are the code and message, and a
    validation failure is nearly always the generation size or the model id."""
    entries = result if isinstance(result, list) else [result]
    code = message = ""
    for entry in entries:
        if isinstance(entry, str):                 # some refusals are plain text, not an envelope
            message = message or entry
            continue
        if not isinstance(entry, dict):
            continue
        extensions = entry.get("extensions") or {}
        if not isinstance(extensions, dict):
            message = message or str(extensions)
            extensions = {}
        details = extensions.get("details") or {}
        if isinstance(details, str):
            message = message or details
            details = {}
        elif not isinstance(details, dict):
            details = {}
        code = code or str(details.get("code") or extensions.get("code") or "")
        message = message or str(details.get("message") or entry.get("message") or entry.get("error") or "")
    reason = f"Leonardo rejected the request ({code or 'unknown error'})"
    if "VALIDATION" in code.upper():
        reason += (
            f": {width}x{height} for model '{model}' is most likely an unsupported generation "
            f"size (the known-good size for this pipeline is 5056x3392)"
        )
    if message:
        reason += f": {message[:400]}"
    raw = json.dumps(result, default=str)
    if len(raw) > 800:
        raw = raw[:800] + "..."
    return f"{reason} | body: {raw}"


def _first_dict(value) -> dict:
    if isinstance(value, dict):
        return value
    if isinstance(value, list):
        for item in value:
            if isinstance(item, dict):
                return item
    return {}


def _pick_str(obj, *keys: str) -> str | None:
    if not isinstance(obj, dict):
        return None
    for key in keys:
        raw = obj.get(key)
        if raw is not None and str(raw).strip():
            return str(raw)
    return None


def _normalize_response(payload) -> dict:
    if isinstance(payload, dict):
        return payload
    if isinstance(payload, list):
        for item in payload:
            if isinstance(item, dict):
                return item
    return {}


def _extract_generation_id(result) -> str | None:
    if isinstance(result, list):
        for entry in result:
            generation_id = _extract_generation_id(entry)
            if generation_id:
                return generation_id
        return None
    result = _normalize_response(result)
    for container in (
        result,
        _first_dict(result.get("generate")),
        _first_dict(result.get("generation")),
        _first_dict(result.get("sdGenerationJob")),
        _first_dict(result.get("generations_by_pk")),
    ):
        generation_id = _pick_str(container, "generationId", "id")
        if generation_id:
            return generation_id
    return None


def _generation_root(generation: dict) -> dict:
    return _first_dict(generation.get("generations_by_pk")) or _first_dict(generation)


def _iter_image_items(images) -> list[dict]:
    items: list[dict] = []
    if isinstance(images, dict):
        images = [images]
    if not isinstance(images, list):
        return items
    for entry in images:
        if isinstance(entry, dict):
            items.append(entry)
        elif isinstance(entry, list):
            for nested in entry:
                if isinstance(nested, dict):
                    items.append(nested)
    return items


def _extract_video_urls(generation) -> list[str]:
    """Mp4s on a finished video generation. A poster image is not the clip."""
    urls: list[str] = []
    if isinstance(generation, list):
        for entry in generation:
            urls.extend(_extract_video_urls(entry))
        return urls
    root = _generation_root(_normalize_response(generation))
    images = root.get("generated_images") or root.get("images") or []
    for item in _iter_image_items(images):
        for key in ("motionMP4URL", "mp4Url", "videoUrl"):
            raw = item.get(key)
            if raw:
                urls.append(str(raw))
        url = str(item.get("url") or "")
        if url.split("?", 1)[0].lower().endswith(".mp4"):
            urls.append(url)
    return urls


def _extract_image_urls(generation) -> list[str]:
    urls: list[str] = []
    if isinstance(generation, list):
        for entry in generation:
            urls.extend(_extract_image_urls(entry))
        return urls
    root = _generation_root(_normalize_response(generation))
    images = root.get("generated_images") or root.get("images") or []
    for item in _iter_image_items(images):
        url = item.get("url")
        if url:
            urls.append(url)
    return urls


def _generation_status(generation) -> str:
    if isinstance(generation, list):
        for entry in generation:
            status = _generation_status(entry)
            if status:
                return status
        return ""
    root = _generation_root(_normalize_response(generation))
    return str(root.get("status") or root.get("generationStatus") or "").upper()


def wait_for_generation(generation_id: str, config: dict, urls=None) -> dict:
    """Ask every few seconds until the generation has a result. ``urls`` picks the result out of
    a generation (default: image or video URLs; the upscaler's result is elsewhere)."""
    urls_of = urls or (lambda result: _extract_image_urls(result) or _extract_video_urls(result))
    poll_interval = float(config.get("poll_interval_seconds", 5))
    poll_timeout = float(config.get("poll_timeout_seconds", 300))
    deadline = time.time() + poll_timeout
    last_status = ""
    while time.time() < deadline:
        result = get_generation(generation_id, config)
        status = _generation_status(result)
        last_status = status or last_status
        if urls_of(result):
            return result
        if status in {"FAILED", "ERROR"}:
            raise LeonardoApiError(f"Generation {generation_id} failed with status {status}: {result}")
        time.sleep(poll_interval)
    raise LeonardoApiError(
        f"Timed out waiting for generation {generation_id} (last status={last_status!r})"
    )


def download_url(url: str, output_path: Path, timeout: float = 120):
    output_path.parent.mkdir(parents=True, exist_ok=True)
    req = request.Request(
        url,
        headers={
            "accept": "image/avif,image/webp,image/apng,image/*,*/*;q=0.8",
            "user-agent": (
                "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 "
                "(KHTML, like Gecko) Chrome/120.0.0.0 Safari/537.36"
            ),
            "referer": "https://app.leonardo.ai/",
        },
        method="GET",
    )
    try:
        with request.urlopen(req, timeout=timeout) as resp:
            output_path.write_bytes(resp.read())
    except error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")
        raise LeonardoApiError(f"Download failed ({exc.code}): {detail}") from exc
    except error.URLError as exc:
        raise LeonardoApiError(f"Download failed: {exc}") from exc


def generate_with_image_reference(
    *,
    prompt: str,
    input_images: list[Path],
    output_path: Path,
    width: int,
    height: int,
    config: dict,
    strengths: list[str] | None = None,
) -> dict:
    if not input_images:
        raise LeonardoApiError("v2 image reference requires at least one input image")
    init_image_ids = [upload_init_image(path, config) for path in input_images]
    capture: dict = {}
    generation_id = create_v2_generation(
        prompt=prompt,
        width=width,
        height=height,
        init_image_ids=init_image_ids,
        config=config,
        capture=capture,
        strengths=strengths,
    )
    result = wait_for_generation(generation_id, config)
    urls = _extract_image_urls(result)
    if not urls:
        raise LeonardoApiError(f"No image URLs in completed generation {generation_id}")
    download_url(urls[0], output_path)
    return {
        "provider": "leonardo",
        "api_version": "v2",
        "model": config.get("model") or DEFAULT_NANO_BANANA_2_MODEL,
        "output_path": str(output_path),
        "generation_id": generation_id,
        "init_image_ids": init_image_ids,
        "init_image_id": init_image_ids[0],
        "source_url": urls[0],
        "width": width,
        "height": height,
        "seed": config.get("seed"),
        "request": capture.get("request"),
        "create_response": capture.get("create_response"),
        "generation_response": result,
        # Leonardo prices each generation on the create response; surface it at the top level
        # so cost is recorded per call instead of being read off the dashboard.
        "cost_usd": _cost_usd(capture.get("create_response")),
    }


def create_upscale_generation(
    *,
    image_id: str,
    width: int,
    height: int,
    factor: int,
    creativity: str,
    config: dict,
    capture: dict | None = None,
) -> str:
    """One Pro Upscaler Creative call on an uploaded image of ``width`` x ``height``. No prompt.
    The body is the one that worked on 2026-12-01 (pad test)."""
    factor, creativity = int(factor), str(creativity).lower()
    if factor not in UPSCALE_FACTORS:
        raise LeonardoApiError(f"upscale factor {factor} is not one of {UPSCALE_FACTORS}")
    if creativity not in UPSCALE_CREATIVITY:
        raise LeonardoApiError(f"creativity {creativity!r} is not one of {UPSCALE_CREATIVITY}")
    returned = int(width) * factor * int(height) * factor
    if returned > UPSCALE_MAX_PIXELS:
        raise LeonardoApiError(
            f"{width}x{height} x{factor} returns {returned:,} px; Leonardo's cap is {UPSCALE_MAX_PIXELS:,}")
    payload = {
        "model": UPSCALE_MODEL,
        "public": False,
        "parameters": {
            "width": int(width),
            "height": int(height),
            "upscale_factor": factor,
            "creativity": creativity,
            "guidances": {"image_reference": [{"image": {"id": str(image_id), "type": "UPLOADED"}}]},
        },
    }
    if capture is not None:
        capture["request"] = json.loads(json.dumps(payload))
    result = _request_json("POST", f"{_generation_base_url(config)}/generations", _api_key(config), payload)
    if capture is not None:
        capture["create_response"] = result
    generation_id = _extract_generation_id(result)
    if not generation_id:
        raise LeonardoApiError(_readable_api_error(result, width, height, UPSCALE_MODEL))
    return str(generation_id)


def upscale_result_urls(generation) -> list[str]:
    """The upscaled picture: ``generated_images[*].generated_image_variation_generics[*].url``.
    The plain ``generated_images[*].url`` is the uploaded input, not the result."""
    root = _generation_root(_normalize_response(generation))
    return [variation["url"]
            for image in root.get("generated_images") or []
            for variation in image.get("generated_image_variation_generics") or []
            if variation.get("url")]


def upscale_image(
    *,
    input_image: Path,
    output_path: Path,
    factor: int,
    creativity: str,
    config: dict,
) -> dict:
    """Upload, upscale, wait, download. The caller checks the returned size."""
    from PIL import Image

    with Image.open(input_image) as opened:
        width, height = opened.size
    image_id = upload_init_image(Path(input_image), config)
    capture: dict = {}
    generation_id = create_upscale_generation(
        image_id=image_id, width=width, height=height, factor=factor, creativity=creativity,
        config=config, capture=capture)
    result = wait_for_generation(generation_id, config, urls=upscale_result_urls)
    url = upscale_result_urls(result)[0]
    download_url(url, Path(output_path))
    return {
        "provider": "leonardo",
        "model": UPSCALE_MODEL,
        "output_path": str(output_path),
        "generation_id": generation_id,
        "init_image_id": image_id,
        "source_url": url,
        "sent_size": [width, height],
        "upscale_factor": int(factor),
        "creativity": str(creativity).lower(),
        "prompt_sent": False,
        "request": capture.get("request"),
        "create_response": capture.get("create_response"),
        "cost_usd": _cost_usd(capture.get("create_response")),
    }


def upscale_exact(
    *,
    picture,
    sent_size: tuple[int, int],
    factor: int,
    creativity: str,
    dest: Path,
    config: dict,
    enlarge_to: tuple[int, int] | None = None,
    upscale=None,
) -> dict:
    """One picture through the upscaler, sizes held exactly: ``picture`` (a PIL image) is shrunk with
    Lanczos to ``sent_size`` and sent as PNG; the return must be exactly ``sent_size`` x ``factor``
    (else LeonardoApiError naming both); it is written to ``dest`` as a real PNG (Leonardo sends JPEG
    bytes), enlarged plainly to ``enlarge_to`` when given. The one path for the cell model and the
    whole-level upscale. ``upscale`` replaces ``upscale_image`` (tests)."""
    import tempfile

    from PIL import Image

    sent_size = (int(sent_size[0]), int(sent_size[1]))
    expected = (sent_size[0] * int(factor), sent_size[1] * int(factor))
    with tempfile.TemporaryDirectory() as tmp:
        sent = Path(tmp) / "sent.png"
        picture.convert("RGB").resize(sent_size, Image.LANCZOS).save(sent)
        raw = Path(tmp) / "returned"
        result = (upscale or upscale_image)(input_image=sent, output_path=raw, factor=int(factor),
                                            creativity=creativity, config=config)
        with Image.open(raw) as returned:
            got = returned.size
            if got != expected:
                raise LeonardoApiError(
                    f"Leonardo returned {got[0]}x{got[1]}, expected {expected[0]}x{expected[1]} "
                    f"({sent_size[0]}x{sent_size[1]} x{factor})")
            out = returned.convert("RGB")
    if enlarge_to and tuple(enlarge_to) != expected:
        out = out.resize((int(enlarge_to[0]), int(enlarge_to[1])), Image.LANCZOS)
    Path(dest).parent.mkdir(parents=True, exist_ok=True)
    out.save(dest, format="PNG")
    result = dict(result)
    result.update({"output_path": str(dest), "sent_size": list(sent_size), "returned_size_leonardo": list(got),
                   "written_size": list(out.size)})
    return result


def _cost_usd(create_response) -> float | None:
    """The generation's price in dollars, if the API reported one."""
    cost = ((create_response or {}).get("generate") or {}).get("cost") or {}
    if str(cost.get("unit", "")).upper() == "DOLLARS" and cost.get("amount") is not None:
        try:
            return float(cost["amount"])
        except (TypeError, ValueError):
            return None
    return None


# Veo 3.1 accepts only these frames, and only these lengths.
VEO31_SIZES = {
    (1280, 720),
    (720, 1280),
    (1920, 1080),
    (1080, 1920),
    (3840, 2160),
    (2160, 3840),
}
VEO31_LITE_SIZES = {(1280, 720), (720, 1280), (1920, 1080), (1080, 1920)}
VEO31_SECONDS = (4, 6, 8)
DEFAULT_VEO31_MODEL = "veo-3.1-lite"
# Leonardo's "Graphic Design 2D" preset. On the site this sits with Graphic Design 3D
# and Game Concept: the 2D game style, the 3D game style, and concept.
GAME_2D_STYLE_ID = "703d6fe5-7f1c-4a9e-8da0-5331f214d5cf"


def video_generation_payload(
    *,
    prompt: str,
    image_id: str,
    model: str = DEFAULT_VEO31_MODEL,
    seconds: int = 4,
    width: int = 1280,
    height: int = 720,
    audio: bool = False,
    style_ids: list[str] | None = None,
    negative_prompt: str = "",
    end_image_id: str | None = None,
) -> dict:
    """The v2 body for one Veo 3.1 clip that starts on an uploaded frame."""
    model = str(model)
    size = (int(width), int(height))
    allowed = VEO31_LITE_SIZES if model == "veo-3.1-lite" else VEO31_SIZES
    if size not in allowed:
        choices = ", ".join(f"{w}x{h}" for w, h in sorted(allowed))
        raise LeonardoApiError(f"{model} does not accept {size[0]}x{size[1]}. Use one of: {choices}")
    if model == "kling-2.5":
        if int(seconds) != 5:
            raise LeonardoApiError(f"kling-2.5 duration must be 5 seconds, not {seconds}")
    elif int(seconds) not in VEO31_SECONDS:
        raise LeonardoApiError(f"Veo 3.1 duration must be 4, 6, or 8 seconds, not {seconds}")
    guidances = {
        "start_frame": [
            {"image": {"id": image_id, "type": "UPLOADED"}},
        ],
    }
    if end_image_id:
        guidances["end_frame"] = [
            {"image": {"id": end_image_id, "type": "UPLOADED"}},
        ]
    parameters = {
        "prompt": prompt,
        "guidances": guidances,
        "duration": int(seconds),
        "motion_has_audio": bool(audio),
        "quantity": 1,
        "width": size[0],
        "height": size[1],
    }
    if style_ids is None:
        parameters["style_ids"] = [GAME_2D_STYLE_ID]
    elif style_ids:
        parameters["style_ids"] = list(style_ids)
    if negative_prompt:
        parameters["negative_prompt"] = negative_prompt
    return {"model": model, "public": False, "parameters": parameters}


def generate_image_to_video(
    *,
    prompt: str,
    input_image: Path,
    output_path: Path,
    config: dict,
    model: str = DEFAULT_VEO31_MODEL,
    seconds: int = 4,
    width: int = 1280,
    height: int = 720,
    audio: bool = False,
    style_ids: list[str] | None = None,
    negative_prompt: str = "",
    end_image: Path | None = None,
) -> dict:
    """Upload the start frame, ask Veo 3.1 for a clip, and save the mp4."""
    image_id = upload_init_image(input_image, config)
    end_image_id = None
    if end_image is not None:
        if Path(end_image).resolve() == Path(input_image).resolve():
            end_image_id = image_id
        else:
            end_image_id = upload_init_image(end_image, config)
    payload = video_generation_payload(
        prompt=prompt,
        image_id=image_id,
        model=model,
        seconds=seconds,
        width=width,
        height=height,
        audio=audio,
        style_ids=style_ids if style_ids is not None else list(config.get("video_style_ids") or [GAME_2D_STYLE_ID]),
        negative_prompt=str(config.get("video_negative_prompt") or negative_prompt),
        end_image_id=end_image_id,
    )
    api_key = _api_key(config)
    base = str(config.get("base_url") or DEFAULT_V2_BASE_URL).rstrip("/")
    if base.endswith("/v1"):
        base = DEFAULT_V2_BASE_URL
    result = _request_json("POST", f"{base}/generations", api_key, payload)
    generation_id = _extract_generation_id(result)
    if not generation_id:
        raise LeonardoApiError(_readable_api_error(result, width, height, model))
    finished = wait_for_generation(generation_id, config)
    urls = _extract_video_urls(finished)
    if not urls:
        raise LeonardoApiError(f"No video URL in completed generation {generation_id}")
    download_url(urls[0], output_path)
    return {
        "provider": "leonardo",
        "api_version": "v2",
        "model": model,
        "output_path": str(output_path),
        "generation_id": generation_id,
        "init_image_id": image_id,
        "source_url": urls[0],
        "width": int(width),
        "height": int(height),
        "seconds": int(seconds),
        "create_response": result,
        "generation_response": finished,
        "cost_usd": _cost_usd(result),
    }


def generate_with_content_reference(
    *,
    prompt: str,
    input_image: Path,
    output_path: Path,
    width: int,
    height: int,
    config: dict,
) -> dict:
    init_image_id = upload_init_image(input_image, config)
    generation_id = create_generation(
        prompt=prompt,
        width=width,
        height=height,
        init_image_id=init_image_id,
        config=config,
    )
    result = wait_for_generation(generation_id, config)
    urls = _extract_image_urls(result)
    if not urls:
        raise LeonardoApiError(f"No image URLs in completed generation {generation_id}")
    download_url(urls[0], output_path)
    return {
        "provider": "leonardo",
        "output_path": str(output_path),
        "generation_id": generation_id,
        "init_image_id": init_image_id,
        "source_url": urls[0],
        "width": width,
        "height": height,
    }
