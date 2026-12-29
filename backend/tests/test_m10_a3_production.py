"""Comprehensive offline tests for M10 Model-First A3 production engine, cache & SSE."""

from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path
from unittest.mock import MagicMock

from fastapi.testclient import TestClient

from app.api.transliterate import get_a3_cache, get_lexical_store, get_optional_provider
from app.config import Settings, get_settings
from app.engine.a3_cache import A3ResultCache, build_a3_cache_key
from app.engine.a3_production import (
    BatchStrategy,
    iter_a3_stream_events,
    run_a3_document,
    segment_into_sher_units,
    validate_a3_batch_lines,
)
from app.linguistics.lexical_store import LexicalStore
from app.main import app
from app.providers.sarvam import ChatCompletionResult, SarvamProviderError
from app.schemas.common import UsageRecord

REPO_ROOT = Path(__file__).resolve().parents[2]


def _make_sher_text(n_shers: int) -> str:
    blocks = [f"دل کی بات کہیں {i}\nخوں شدن دل کی {i}" for i in range(1, n_shers + 1)]
    return "\n\n".join(blocks)


def _mock_a3_provider(
    *,
    delay_by_marker: dict[str, float] | None = None,
    fail_marker: str | None = None,
    fail_error_type: str = "rate_limit",
    malform_first_call: bool = False,
) -> tuple[MagicMock, dict[str, int]]:
    prov = MagicMock()
    stats = {"calls": 0}
    lock = threading.Lock()

    def _complete_chat(**kwargs):
        with lock:
            stats["calls"] += 1
            call_num = stats["calls"]
        user_obj = json.loads(kwargs["messages"][1]["content"])
        tgt = user_obj.get("target_lines") or []

        for t in tgt:
            u = t["urdu"]
            if delay_by_marker:
                for m, secs in delay_by_marker.items():
                    if m in u:
                        time.sleep(secs)
            if fail_marker and fail_marker in u:
                raise SarvamProviderError(
                    f"simulated {fail_error_type}", error_type=fail_error_type
                )

        if malform_first_call and call_num == 1:
            content = "{broken json"
        else:
            rows = [
                {
                    "d": f"देवनागरी {idx}",
                    "r": f"roman {t['id']}",
                }
                for idx, t in enumerate(tgt, start=1)
            ]
            content = json.dumps({"lines": rows}, ensure_ascii=False)

        return ChatCompletionResult(
            model=kwargs.get("model", "deepseekv4.1-flash-1017"),
            content=content,
            finish_reason="stop",
            usage=UsageRecord(
                provider="sarvam",
                model_id=kwargs.get("model", "deepseekv4.1-flash-1017"),
                input_tokens=300,
                output_tokens=120,
                estimated_cost_inr=0.0108,
                timestamp="2026-12-29T00:00:00+00:00",
                latency_ms=10.0,
                experiment_id="mock_a3",
                success=True,
            ),
        )

    prov.complete_chat.side_effect = _complete_chat
    return prov, stats


def test_segmentation_handles_single_mixed_and_ten_shers() -> None:
    for n in (1, 2, 5, 10):
        txt = _make_sher_text(n)
        _, units = segment_into_sher_units(txt)
        assert len(units) == n
    # Mixed length (blank lines + standalone misra + 3-line stanza split cleanly)
    mixed = "شعر ایک\nشعر دو\n\nتنہا مصرع\n\nالف\nب\nج"
    _, m_units = segment_into_sher_units(mixed)
    assert len(m_units) == 4
    assert m_units[1].urdu_lines == ["تنہا مصرع"]
    assert m_units[2].urdu_lines == ["الف", "ب"]
    assert m_units[3].urdu_lines == ["ج"]


def test_cold_and_warm_cache_and_context_isolation() -> None:
    cache = A3ResultCache(max_entries=16, ttl_seconds=60)
    prov, stats = _mock_a3_provider()
    txt = _make_sher_text(1)

    r1 = asyncio.run(run_a3_document(txt, provider=prov, cache=cache, use_cache=True))
    assert r1.status == "complete"
    assert r1.api_calls == 1
    assert r1.cache_hits == 0

    t0 = time.perf_counter()
    r2 = asyncio.run(run_a3_document(txt, provider=prov, cache=cache, use_cache=True))
    warm_ms = (time.perf_counter() - t0) * 1000.0
    assert r2.status == "complete"
    assert r2.api_calls == 0
    assert r2.cache_hits == 1
    assert warm_ms < 100.0  # Engineering target: cached < 100ms

    # Cold-cache bypass performs zero reads & zero writes
    r3 = asyncio.run(run_a3_document(txt, provider=prov, cache=cache, use_cache=False))
    assert r3.api_calls == 1
    assert stats["calls"] == 2

    # Different surrounding context MUST produce a distinct cache key (no cross-context hit!)
    k1 = build_a3_cache_key(
        target_lines=["دل کی بات"],
        ghazal_context=["دل کی بات", "شب و روز"],
        line_boundaries=[True, True],
        model_id="deepseekv4.1-flash-1017",
        prompt_version="v2",
    )
    k2 = build_a3_cache_key(
        target_lines=["دل کی بات"],
        ghazal_context=["دل کی بات", "چراغ بجھا"],
        line_boundaries=[True, True],
        model_id="deepseekv4.1-flash-1017",
        prompt_version="v2",
    )
    assert k1 != k2


def test_singleflight_deduplicates_concurrent_identical_requests() -> None:
    cache = A3ResultCache(max_entries=16, ttl_seconds=60)
    prov, stats = _mock_a3_provider(delay_by_marker={"1": 0.08})
    txt = _make_sher_text(1)

    async def _both():
        return await asyncio.gather(
            run_a3_document(txt, provider=prov, cache=cache, use_cache=True),
            run_a3_document(txt, provider=prov, cache=cache, use_cache=True),
        )

    r1, r2 = asyncio.run(_both())
    assert r1.status == "complete" and r2.status == "complete"
    assert stats["calls"] == 1  # Coalesced! Only 1 provider call for 2 concurrent identical runs.
    assert cache.stats()["coalesced"] >= 1


def test_out_of_order_b5_preserves_original_poem_order_and_streams() -> None:
    # Batch 0 (sher 1) slower than batch 1 (sher 2) -> must STILL emit in strict order!
    prov, _ = _mock_a3_provider(delay_by_marker={"1": 0.12, "2": 0.01})
    txt = _make_sher_text(2)

    doc = asyncio.run(
        run_a3_document(
            txt,
            provider=prov,
            batch_strategy=BatchStrategy.B5,
            batch_shers=1,
            max_concurrency=2,
            use_cache=False,
        )
    )
    assert doc.status == "complete"
    assert doc.roman.splitlines()[0].endswith("L1")
    assert doc.roman.splitlines()[3].endswith("L4")

    # Progressive SSE stream yields sher 0 BEFORE sher 1
    async def _collect():
        evs = []
        async for e in iter_a3_stream_events(
            txt,
            provider=prov,
            batch_strategy=BatchStrategy.B5,
            batch_shers=1,
            max_concurrency=2,
            use_cache=False,
        ):
            evs.append(e)
        return evs

    events = asyncio.run(_collect())
    sher_idxs = [e["unit"]["unit_index"] for e in events if e["event"] == "sher"]
    assert sher_idxs == [0, 1]
    assert events[-1]["event"] == "complete"


def test_partial_rate_limit_failure_and_selective_malformed_repair() -> None:
    # Rate-limit on batch 2 preserves batch 1 honestly as partial, never cached as complete.
    cache = A3ResultCache(max_entries=16, ttl_seconds=60)
    prov_rl, _ = _mock_a3_provider(fail_marker="2", fail_error_type="rate_limit")
    doc_rl = asyncio.run(
        run_a3_document(
            _make_sher_text(2),
            provider=prov_rl,
            batch_strategy=BatchStrategy.B5,
            batch_shers=1,
            max_concurrency=2,
            cache=cache,
            use_cache=True,
        )
    )
    assert doc_rl.status == "partial"
    assert doc_rl.execution_status == "hybrid_degraded"
    assert doc_rl.units[0].status == "complete"
    assert doc_rl.units[1].status == "failed"

    # Malformed first call triggers single selective repair and succeeds!
    prov_rep, stats_rep = _mock_a3_provider(malform_first_call=True)
    doc_rep = asyncio.run(
        run_a3_document(
            _make_sher_text(1),
            provider=prov_rep,
            max_repairs=1,
            use_cache=False,
        )
    )
    assert doc_rep.status == "complete"
    assert doc_rep.units[0].repair_attempted is True
    assert stats_rep["calls"] == 2


def test_validator_allows_ocr_segmentation_and_catches_defects() -> None:
    # 1:many / many:1 word counts differ from source — MUST NOT fail naive word count!
    ok_issues = validate_a3_batch_lines(
        ["L1"],
        ["شامِغم میں چپ"],
        ["शाम-ए-ग़म में चुप"],
        ["shām-e-ġham meñ chup"],
    )
    assert ok_issues == []

    bad = validate_a3_batch_lines(
        ["L1"],
        ["شام و سحر"],
        ["Note: शाम-ओ-ओ-सहर -गी"],
        ["shām-o-o-sahar -gī"],
    )
    codes = {i.code for i in bad}
    assert "duplicate_atf_connector" in codes
    assert "leading_orphan_hyphen" in codes
    assert "unexpected_prose" in codes


def test_api_routes_a3_text_page_stream_and_legacy_rollback() -> None:
    store = LexicalStore(":memory:")
    store.load_seed_json(REPO_ROOT / "data" / "lexicon" / "seed_urdu_lexicon.json")
    cache = A3ResultCache(max_entries=16, ttl_seconds=60)
    prov, _ = _mock_a3_provider()

    def _a3_settings() -> Settings:
        return Settings(
            _env_file=None,
            allow_live_inference=True,
            hybrid_strategy="model_first_a3",
            a3_batch_strategy="B5",
            a3_batch_shers=1,
            sarvam_api_key="dummy-test-key",  # type: ignore[arg-type]
        )

    app.dependency_overrides[get_settings] = _a3_settings
    app.dependency_overrides[get_lexical_store] = lambda: store
    app.dependency_overrides[get_optional_provider] = lambda: prov
    app.dependency_overrides[get_a3_cache] = lambda: cache
    try:
        client = TestClient(app)
        # Health exposes safe strategy without secrets
        hr = client.get("/api/health")
        assert hr.status_code == 200
        assert hr.json()["hybrid_strategy"] == "model_first_a3"

        # Text endpoint uses A3 and never fabricates token annotations
        tr = client.post(
            "/api/transliterate",
            json={"text": _make_sher_text(2), "mode": "hybrid"},
        )
        assert tr.status_code == 200
        tb = tr.json()
        assert tb["metadata"]["method"] == "model_first_a3"
        assert tb["metadata"]["annotations_available"] is False
        assert tb["diagnostics"] is None

        # Page endpoint achieves parity on the exact same A3 engine & warm cache!
        pr = client.post(
            "/api/page/transliterate",
            json={"text": _make_sher_text(2), "mode": "hybrid"},
        )
        assert pr.status_code == 200
        pb = pr.json()
        assert pb["devanagari"] == tb["devanagari"]
        assert pb["total_estimated_cost_inr"] == 0.0  # Warm cache hit!

        # SSE stream endpoint returns valid framed events
        sr = client.post(
            "/api/transliterate/stream",
            json={"text": _make_sher_text(2), "mode": "hybrid"},
        )
        assert sr.status_code == 200
        assert "event: sher" in sr.text
        assert "event: complete" in sr.text

        # Offline mode stays 100% intact with zero provider calls
        off = client.post("/api/transliterate", json={"text": "خوں شدن", "mode": "offline"})
        assert off.status_code == 200
        assert off.json()["metadata"]["execution_status"] == "offline"
    finally:
        app.dependency_overrides.clear()
        store.close()
