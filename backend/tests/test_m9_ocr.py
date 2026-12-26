"""Offline tests for M9 OCR modules, layout reconstruction, and page API endpoints."""

from __future__ import annotations

from io import BytesIO
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from PIL import Image, ImageDraw
from sarvamai.core.api_error import ApiError

from app.api.page import split_poetry_into_chunks
from app.config import Settings, get_settings
from app.main import app
from app.ocr.base import OcrError, sanitize_filename, validate_image_bytes
from app.ocr.evaluation import attribute_error, compute_ocr_metrics, count_diacritics
from app.ocr.layout import reconstruct_poetry_layout
from app.ocr.preprocessing import preprocess_image
from app.ocr.sarvam_document_ai import SarvamDocumentAiProvider
from app.ocr.schemas import (
    BoundingBox,
    OcrBlock,
    OcrProcessingStatus,
    OcrProvider,
    PreprocessingVariant,
)
from app.ocr.tesseract_local import _parse_tsv_to_blocks


def _make_png_bytes(width: int = 120, height: int = 80, *, with_lines: bool = False) -> bytes:
    img = Image.new("RGB", (width, height), color=(250, 248, 242))
    if with_lines:
        draw = ImageDraw.Draw(img)
        draw.rectangle([12, 18, width - 12, 24], fill=(20, 20, 20))
        draw.rectangle([12, 42, width - 12, 48], fill=(20, 20, 20))
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes(width: int = 100, height: int = 60) -> bytes:
    img = Image.new("RGB", (width, height), color=(255, 255, 255))
    buf = BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_validate_image_bytes_accepts_png_and_jpeg() -> None:
    png = validate_image_bytes(_make_png_bytes(), filename="../../poetry/page 01.png")
    assert png.mime_type == "image/png"
    assert png.filename == "page 01.png"
    assert len(png.sha256) == 64

    jpg = validate_image_bytes(_make_jpeg_bytes(), filename="sample.jpg")
    assert jpg.mime_type == "image/jpeg"
    assert jpg.pil_format == "JPEG"


@pytest.mark.parametrize(
    ("data", "filename", "code"),
    [
        (b"", "empty.png", "empty_file"),
        (b"not an image", "evil.pdf", "unsupported_format"),
        (b"\x89PNG\r\n\x1a\ncorrupted", "bad.png", "corrupt_image"),
        (_make_png_bytes(40, 30), "fake.bmp", "unsupported_extension"),
        (_make_png_bytes(width=100, height=100), "big.png", "dimensions_too_large"),
    ],
)
def test_validate_image_bytes_rejects_bad_inputs(data: bytes, filename: str, code: str) -> None:
    with pytest.raises(OcrError) as exc_info:
        validate_image_bytes(data, filename=filename, max_dimension=80)
    assert exc_info.value.error_code == code


def test_sanitize_filename_strips_paths() -> None:
    assert sanitize_filename(r"C:\secret\..\dir\scan.png") == "scan.png"
    assert sanitize_filename(None) == "page.png"


@pytest.mark.parametrize(
    "variant",
    [
        PreprocessingVariant.P0,
        PreprocessingVariant.P1,
        PreprocessingVariant.P2,
        PreprocessingVariant.P3,
        PreprocessingVariant.P4,
        PreprocessingVariant.P5,
    ],
)
def test_preprocessing_variants_deterministic(variant: PreprocessingVariant) -> None:
    raw = _make_png_bytes(80, 60, with_lines=True)
    out, meta = preprocess_image(raw, variant=variant, original_format="PNG")
    assert len(out) > 0
    assert meta.variant is variant
    if variant is PreprocessingVariant.P0:
        assert out == raw
        assert meta.applied is False
    elif variant is PreprocessingVariant.P2:
        assert (meta.output_width, meta.output_height) == (160, 120)
    elif variant is PreprocessingVariant.P3:
        assert (meta.output_width, meta.output_height) == (240, 180)
    elif variant is PreprocessingVariant.P5:
        assert meta.skew_angle_deg == 0.0
        assert meta.applied is False


def test_parse_tsv_preserves_real_confidences_and_skips_negative() -> None:
    tsv = "\n".join(
        [
            "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext",
            "1\t1\t0\t0\t0\t0\t0\t0\t200\t100\t-1\t",
            "5\t1\t1\t1\t1\t1\t10\t20\t40\t15\t82.5\tجنبش",
            "5\t1\t1\t1\t1\t2\t55\t20\t25\t15\t-1\tلب",
        ]
    )
    blocks, mean_conf = _parse_tsv_to_blocks(tsv, image_width=200, image_height=100)
    assert len(blocks) == 1
    words = blocks[0].lines[0].words
    assert words[0].confidence == pytest.approx(0.825)
    assert words[1].confidence is None  # Never fabricated!
    assert mean_conf == pytest.approx(0.825)


def test_layout_preserves_provider_grouped_couplets_and_flags_page_number() -> None:
    blocks = [
        OcrBlock(
            block_id="p1-b1",
            text="12",
            raw_order=0,
            reading_order=0,
            layout_tag="page_number",
            bbox=BoundingBox(x=10, y=5, width=20, height=12, norm_y1=0.02),
        ),
        OcrBlock(
            block_id="p1-b2",
            text="مصرع اول\nمصرع دوم",
            raw_order=1,
            reading_order=1,
            layout_tag="paragraph",
            bbox=BoundingBox(x=20, y=60, width=200, height=60),
        ),
        OcrBlock(
            block_id="p1-b3",
            text="مصرع سوم\nمصرع چہارم",
            raw_order=2,
            reading_order=2,
            layout_tag="paragraph",
            bbox=BoundingBox(x=20, y=150, width=200, height=60),
        ),
    ]
    layout = reconstruct_poetry_layout(blocks, page_height=300)
    assert len(layout.excluded_lines) == 1
    assert layout.excluded_lines[0].role == "page_number"
    assert len(layout.couplet_groups) == 2
    assert "\n\n" in layout.reconstructed_text
    codes = {w.code for w in layout.warnings}
    assert "non_poetry_elements_flagged" in codes
    assert "block_grouped_couplets" in codes


def test_sarvam_doc_ai_disabled_raises_503() -> None:
    settings = Settings(allow_document_ocr=False)
    provider = SarvamDocumentAiProvider(settings)
    img = validate_image_bytes(_make_png_bytes(), filename="p.png")
    with pytest.raises(OcrError) as exc_info:
        provider.extract_page(img)
    assert exc_info.value.status_code == 503
    assert exc_info.value.error_code == "doc_ai_disabled"


def test_sarvam_doc_ai_mocked_parse_poll_results() -> None:
    captured: dict[str, object] = {}

    class FakeDocAi:
        def parse(self, **kwargs):
            captured["parse_kwargs"] = kwargs
            return SimpleNamespace(job_id="job-123", status="processing")

        def get_status(self, job_id: str):
            assert job_id == "job-123"
            return SimpleNamespace(status="completed")

        def get_results(self, job_id: str, **kwargs):
            captured["results_kwargs"] = kwargs
            return SimpleNamespace(
                usage=SimpleNamespace(pages_succeeded=1),
                documents=[
                    SimpleNamespace(
                        warnings=[],
                        pages=[
                            SimpleNamespace(
                                image_width=292,
                                image_height=542,
                                blocks=[
                                    SimpleNamespace(
                                        block_id="p1-b1",
                                        text=(
                                            "کیا وجہ کہیں خوں شدن دل کی پیارے\n"
                                            "دیکھو تو ہو آئینے میں تم جنبش لب کو"
                                        ),
                                        layout_tag="paragraph",
                                        reading_order=1,
                                        coordinates=None,
                                        bbox_norm=[0.1, 0.2, 0.9, 0.4],
                                    )
                                ],
                            )
                        ],
                    )
                ],
            )

    settings = Settings(
        allow_document_ocr=True, sarvam_api_key="dummy-test-key", ocr_cost_per_page_inr=0.5
    )
    provider = SarvamDocumentAiProvider(
        settings,
        sdk_client=SimpleNamespace(doc_ai=FakeDocAi()),
        poll_interval_seconds=0.0,
        max_poll_attempts=3,
    )
    img = validate_image_bytes(_make_png_bytes(), filename="sample.png")
    doc = provider.extract_page(img, variant=PreprocessingVariant.P0)

    assert doc.provider is OcrProvider.SARVAM_DOC_AI
    assert doc.status is OcrProcessingStatus.SUCCESS
    assert doc.estimated_cost_inr == pytest.approx(0.5)
    assert doc.provider_job_id == "job-123"
    assert doc.pages[0].confidence is None  # Never fabricated!
    assert "text_layout" not in captured["parse_kwargs"]  # Avoids TEXT_LAYOUT_REQUIRES_DIGITAL_TEXT
    assert "include" not in captured["results_kwargs"]  # Avoids UNKNOWN_INCLUDE on parse jobs


def test_sarvam_doc_ai_rate_limit_error_mapped_to_429() -> None:
    class RateLimitDocAi:
        def parse(self, **kwargs):
            raise ApiError(status_code=429, body={"message": "too many requests"})

    settings = Settings(allow_document_ocr=True, sarvam_api_key="dummy-test-key")
    provider = SarvamDocumentAiProvider(
        settings, sdk_client=SimpleNamespace(doc_ai=RateLimitDocAi())
    )
    img = validate_image_bytes(_make_png_bytes(), filename="sample.png")
    with pytest.raises(OcrError) as exc_info:
        provider.extract_page(img)
    assert exc_info.value.status_code == 429
    assert exc_info.value.error_code == "rate_limited"


def test_split_poetry_into_chunks_preserves_couplets() -> None:
    text = "ل1\nل2\n\nل3\nل4\n\nل5\nل6"
    chunks = split_poetry_into_chunks(text, max_lines=2, max_chars=200)
    assert len(chunks) == 3
    assert chunks[0] == (0, 1, "ل1\nل2")
    assert chunks[1] == (3, 4, "ل3\nل4")
    assert chunks[2] == (6, 7, "ل5\nل6")


def test_ocr_evaluation_metrics_and_attribution() -> None:
    m = compute_ocr_metrics("جنبش لب\nدوسری سطر", "جنبش لب\nدوسری سطر")
    assert m.cer_exact == 0.0
    assert m.wer_exact == 0.0
    assert m.line_count_diff == 0
    assert count_diacritics("اسدؔ خوں")["takhallus"] == 1
    assert (
        attribute_error(ocr_cer=0.2, line_count_diff=0, translit_matches_on_gold_urdu=True)
        == "ocr_error"
    )
    assert (
        attribute_error(ocr_cer=0.01, line_count_diff=2, translit_matches_on_gold_urdu=True)
        == "layout_error"
    )
    assert (
        attribute_error(ocr_cer=0.0, line_count_diff=0, translit_matches_on_gold_urdu=False)
        == "transliteration_error"
    )


def test_api_health_and_ocr_extract_guardrails(monkeypatch: pytest.MonkeyPatch) -> None:
    def _override_settings() -> Settings:
        return Settings(allow_document_ocr=False, allow_live_inference=False, sarvam_api_key=None)

    app.dependency_overrides[get_settings] = _override_settings
    try:
        client = TestClient(app)
        h = client.get("/api/health")
        assert h.status_code == 200
        body = h.json()
        assert body["doc_ai_ocr_enabled"] is False
        assert "tesseract_available" in body
        assert "tesseract_urdu_ready" in body

        # Disallowed live Doc AI returns 503.
        r = client.post(
            "/api/ocr/extract",
            files={"file": ("page.png", _make_png_bytes(), "image/png")},
            data={"provider": "sarvam_doc_ai", "preprocessing": "P0"},
        )
        assert r.status_code == 503

        # Unsupported upload rejected cleanly.
        bad = client.post(
            "/api/ocr/extract",
            files={"file": ("note.txt", b"hello", "text/plain")},
            data={"provider": "tesseract_local", "preprocessing": "P0"},
        )
        assert bad.status_code == 415
    finally:
        app.dependency_overrides.clear()


def test_api_page_transliterate_partial_chunk_recovery(monkeypatch: pytest.MonkeyPatch) -> None:
    calls = {"n": 0}

    def _fake_pipeline(text: str, **kwargs):
        calls["n"] += 1
        if calls["n"] == 2:
            raise RuntimeError("simulated transient chunk failure")
        return SimpleNamespace(
            original=text,
            devanagari="देवनागरी",
            roman="roman",
            status="complete",
            warnings=[],
            unresolved=[],
            metadata={"execution_status": "offline", "estimated_cost_inr": 0.0},
        )

    monkeypatch.setattr("app.api.page.run_hybrid_pipeline", _fake_pipeline)
    client = TestClient(app)
    res = client.post(
        "/api/page/transliterate",
        json={
            "text": "مصرع اول\nمصرع دوم\n\nمصرع سوم\nمصرع چہارم",
            "mode": "offline",
            "chunk_max_lines": 2,
        },
    )
    assert res.status_code == 200
    payload = res.json()
    assert payload["overall_status"] == "partial"
    assert payload["succeeded_chunks"] == 1
    assert payload["failed_chunks"] == 1
    assert payload["chunks"][0]["devanagari"] == "देवनागरी"
    assert payload["chunks"][1]["status"] == "failed"


def test_scan_04_strictly_blocked_by_runner_script() -> None:
    import importlib.util

    script_path = Path(__file__).resolve().parents[2] / "scripts" / "run_m9_scans.py"
    spec = importlib.util.spec_from_file_location("run_m9_scans", script_path)
    assert spec and spec.loader
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    with pytest.raises(RuntimeError, match="not authorised"):
        mod._assert_authorized("scan_04.png")
