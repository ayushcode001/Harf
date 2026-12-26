"""OCR provider protocol and safe image upload validation."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Protocol

from PIL import Image, UnidentifiedImageError

from app.ocr.schemas import OcrDocument, OcrProvider, PreprocessingVariant

PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
JPEG_MAGIC = b"\xff\xd8\xff"

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg"}
ALLOWED_FORMATS = {"PNG": "image/png", "JPEG": "image/jpeg"}


class OcrError(RuntimeError):
    """Sanitised error raised for invalid uploads or OCR provider failures."""

    def __init__(
        self,
        message: str,
        *,
        error_code: str = "ocr_error",
        status_code: int = 400,
    ) -> None:
        super().__init__(message)
        self.error_code = error_code
        self.status_code = status_code


@dataclass(frozen=True)
class ValidatedImage:
    """Validated PNG/JPEG image payload ready for preprocessing and OCR."""

    data: bytes
    filename: str
    mime_type: str
    pil_format: str
    width: int
    height: int
    sha256: str


def sanitize_filename(raw_name: str | None) -> str:
    """Strip directory components and control chars from an uploaded filename."""
    if not raw_name:
        return "page.png"
    base = Path(raw_name.replace("\\", "/")).name
    cleaned = "".join(ch for ch in base if ch.isprintable() and ch not in '<>:"/\\|?*').strip()
    if not cleaned:
        return "page.png"
    return cleaned[:120]


def validate_image_bytes(
    data: bytes,
    *,
    filename: str | None = None,
    max_file_bytes: int = 10 * 1024 * 1024,
    max_dimension: int = 4096,
) -> ValidatedImage:
    """Validate uploaded image bytes via magic headers, size, and Pillow verification."""
    if not data:
        raise OcrError("Uploaded file is empty.", error_code="empty_file", status_code=422)
    if len(data) > max_file_bytes:
        max_mb = max_file_bytes / (1024 * 1024)
        raise OcrError(
            f"Uploaded image exceeds maximum size of {max_mb:.1f} MB.",
            error_code="file_too_large",
            status_code=413,
        )

    is_png = data.startswith(PNG_MAGIC)
    is_jpeg = data.startswith(JPEG_MAGIC)
    if not (is_png or is_jpeg):
        raise OcrError(
            "Unsupported file format. Please upload a PNG or JPEG image.",
            error_code="unsupported_format",
            status_code=415,
        )

    safe_name = sanitize_filename(filename)
    ext = Path(safe_name).suffix.lower()
    if ext and ext not in ALLOWED_EXTENSIONS:
        raise OcrError(
            "Unsupported file extension. Only .png, .jpg, and .jpeg are allowed.",
            error_code="unsupported_extension",
            status_code=415,
        )

    try:
        with Image.open(BytesIO(data)) as img:
            img.verify()
        with Image.open(BytesIO(data)) as img:
            pil_format = (img.format or "").upper()
            width, height = img.size
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise OcrError(
            "Image file is corrupted or unreadable.",
            error_code="corrupt_image",
            status_code=422,
        ) from exc

    mime_type = ALLOWED_FORMATS.get(pil_format)
    if mime_type is None:
        raise OcrError(
            "Unsupported decoded image format. Only PNG and JPEG are allowed.",
            error_code="unsupported_format",
            status_code=415,
        )
    if (is_png and pil_format != "PNG") or (is_jpeg and pil_format != "JPEG"):
        raise OcrError(
            "Image header does not match decoded image format.",
            error_code="format_mismatch",
            status_code=422,
        )
    if width <= 0 or height <= 0:
        raise OcrError(
            "Image has invalid dimensions.", error_code="invalid_dimensions", status_code=422
        )
    if width > max_dimension or height > max_dimension:
        raise OcrError(
            f"Image dimensions ({width}×{height}) exceed limit of {max_dimension}px per side.",
            error_code="dimensions_too_large",
            status_code=422,
        )

    sha256 = hashlib.sha256(data).hexdigest()
    return ValidatedImage(
        data=data,
        filename=safe_name,
        mime_type=mime_type,
        pil_format=pil_format,
        width=width,
        height=height,
        sha256=sha256,
    )


class OcrProviderBase(Protocol):
    """Protocol implemented by all OCR providers."""

    provider: OcrProvider

    def extract_page(
        self,
        image: ValidatedImage,
        *,
        variant: PreprocessingVariant = PreprocessingVariant.P0,
    ) -> OcrDocument:
        """Extract text and layout metadata from a single validated page image."""
        ...
