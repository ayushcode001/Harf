"""Deterministic Pillow-only image preprocessing variants for Nastaliq OCR (M9.3).

Designed to preserve small Urdu diacritics (nuqta, hamza, zer/zabar/pesh, noon-ghunna,
takhallus marks) without destructive binarisation or generative restoration.
"""

from __future__ import annotations

from io import BytesIO
from typing import Any

from PIL import Image, ImageChops, ImageFilter, ImageOps

from app.ocr.schemas import PreprocessingResult, PreprocessingVariant


def _to_png_bytes(img: Image.Image) -> bytes:
    buf = BytesIO()
    img.save(buf, format="PNG", optimize=False)
    return buf.getvalue()


def _estimate_skew_angle(gray: Image.Image, *, max_angle: float = 4.0, step: float = 0.5) -> float:
    """Estimate small page skew via horizontal projection variance on a downscaled copy.

    Returns 0.0 when no angle meaningfully improves projection sharpness.
    """
    max_side = 360
    scale = min(1.0, max_side / max(gray.width, gray.height))
    small = gray.resize(
        (max(1, int(gray.width * scale)), max(1, int(gray.height * scale))),
        Image.Resampling.BILINEAR,
    )
    # Invert dark text on light background so text pixels have high intensity.
    inv = ImageOps.invert(small)
    w, h = inv.size
    if w < 16 or h < 16:
        return 0.0

    def _projection_score(angle: float) -> float:
        rotated = inv.rotate(angle, resample=Image.Resampling.BILINEAR, expand=False, fillcolor=0)
        pixels = list(rotated.get_flattened_data())
        row_sums = [sum(pixels[r * w : (r + 1) * w]) for r in range(h)]
        # Squared diffs between adjacent rows peak when text lines align horizontally.
        return float(sum((row_sums[i + 1] - row_sums[i]) ** 2 for i in range(h - 1)))

    baseline_score = _projection_score(0.0)
    best_angle = 0.0
    best_score = baseline_score

    steps = int(round(max_angle / step))
    for i in range(-steps, steps + 1):
        if i == 0:
            continue
        angle = round(i * step, 2)
        score = _projection_score(angle)
        if score > best_score:
            best_score = score
            best_angle = angle

    # Only deskew when variance meaningfully beats 0° (avoids gratuitous resampling).
    if baseline_score <= 0 or best_score < baseline_score * 1.08:
        return 0.0
    return best_angle


def _conservative_local_threshold(
    gray: Image.Image, *, radius: int = 12, offset: int = 14
) -> Image.Image:
    """Gentle local mean threshold using Pillow BoxBlur to keep fine dots intact."""
    local_mean = gray.filter(ImageFilter.BoxBlur(radius=radius))
    # Subtract offset so faint background noise stays white while thin ink stays dark.
    shifted_mean = local_mean.point(lambda p: max(0, p - offset))
    diff = ImageChops.subtract(shifted_mean, gray)
    # Pixels meaningfully darker than local mean become black; others stay white.
    return diff.point(lambda d: 0 if d > 2 else 255, mode="L")


def preprocess_image(
    data: bytes,
    variant: PreprocessingVariant = PreprocessingVariant.P0,
    *,
    original_format: str = "PNG",
) -> tuple[bytes, PreprocessingResult]:
    """Apply a deterministic preprocessing variant and return `(bytes, metadata)`."""
    with Image.open(BytesIO(data)) as raw_img:
        raw_img.load()
        orig_w, orig_h = raw_img.size
        # Normalize EXIF orientation conservatively when present.
        img = ImageOps.exif_transpose(raw_img)
        if img.mode not in {"RGB", "L"}:
            img = img.convert("RGB")

    params: dict[str, Any] = {}
    skew_angle: float | None = None
    applied = True
    out_bytes: bytes
    out_format = "PNG"

    if variant is PreprocessingVariant.P0:
        out_bytes = data
        out_format = (
            original_format.upper() if original_format.upper() in {"PNG", "JPEG"} else "PNG"
        )
        out_w, out_h = orig_w, orig_h
        applied = False
        params = {"operation": "identity"}
    elif variant is PreprocessingVariant.P1:
        gray = ImageOps.grayscale(img)
        processed = ImageOps.autocontrast(gray, cutoff=0.5)
        out_bytes = _to_png_bytes(processed)
        out_w, out_h = processed.size
        params = {"grayscale": True, "autocontrast_cutoff_pct": 0.5}
    elif variant is PreprocessingVariant.P2:
        scale = 2
        processed = img.resize((img.width * scale, img.height * scale), Image.Resampling.LANCZOS)
        out_bytes = _to_png_bytes(processed)
        out_w, out_h = processed.size
        params = {"scale": scale, "resample": "LANCZOS"}
    elif variant is PreprocessingVariant.P3:
        scale = 3
        upscaled = img.resize((img.width * scale, img.height * scale), Image.Resampling.LANCZOS)
        processed = upscaled.filter(ImageFilter.UnsharpMask(radius=1.2, percent=90, threshold=4))
        out_bytes = _to_png_bytes(processed)
        out_w, out_h = processed.size
        params = {
            "scale": scale,
            "resample": "LANCZOS",
            "unsharp_mask": {"radius": 1.2, "percent": 90, "threshold": 4},
        }
    elif variant is PreprocessingVariant.P4:
        gray = ImageOps.autocontrast(ImageOps.grayscale(img), cutoff=0.5)
        upscaled = gray.resize((gray.width * 2, gray.height * 2), Image.Resampling.LANCZOS)
        processed = _conservative_local_threshold(upscaled, radius=14, offset=12)
        out_bytes = _to_png_bytes(processed)
        out_w, out_h = processed.size
        params = {"scale": 2, "local_threshold": {"radius": 14, "offset": 12}}
    elif variant is PreprocessingVariant.P5:
        gray = ImageOps.grayscale(img)
        skew_angle = _estimate_skew_angle(gray, max_angle=4.0, step=0.5)
        if abs(skew_angle) >= 0.5:
            processed = img.rotate(
                skew_angle,
                resample=Image.Resampling.BICUBIC,
                expand=True,
                fillcolor=(255, 255, 255) if img.mode == "RGB" else 255,
            )
            applied = True
        else:
            processed = img
            applied = False
            skew_angle = 0.0
        out_bytes = _to_png_bytes(processed)
        out_w, out_h = processed.size
        params = {"skew_angle_deg": skew_angle, "min_threshold_gain": 1.08, "max_angle_deg": 4.0}
    else:
        raise ValueError(f"Unsupported preprocessing variant: {variant}")

    meta = PreprocessingResult(
        variant=variant,
        original_width=orig_w,
        original_height=orig_h,
        output_width=out_w,
        output_height=out_h,
        output_format=out_format,
        output_bytes_len=len(out_bytes),
        params=params,
        applied=applied,
        skew_angle_deg=skew_angle,
    )
    return out_bytes, meta
