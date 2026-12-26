"""Harf M9 OCR and single-page Nastaliq recognition package."""

from app.ocr.base import OcrError, OcrProviderBase, ValidatedImage, validate_image_bytes
from app.ocr.layout import LayoutResult, reconstruct_poetry_layout
from app.ocr.preprocessing import preprocess_image
from app.ocr.schemas import (
    BoundingBox,
    OcrBlock,
    OcrDocument,
    OcrLine,
    OcrPage,
    OcrProcessingStatus,
    OcrProvider,
    OcrWarning,
    OcrWord,
    PreprocessingResult,
    PreprocessingVariant,
)

__all__ = [
    "BoundingBox",
    "LayoutResult",
    "OcrBlock",
    "OcrDocument",
    "OcrError",
    "OcrLine",
    "OcrPage",
    "OcrProcessingStatus",
    "OcrProvider",
    "OcrProviderBase",
    "OcrWarning",
    "OcrWord",
    "PreprocessingResult",
    "PreprocessingVariant",
    "ValidatedImage",
    "preprocess_image",
    "reconstruct_poetry_layout",
    "validate_image_bytes",
]
