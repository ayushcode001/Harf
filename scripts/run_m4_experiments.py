"""Controlled, cached, budget-capped M4 experiment runner (dev fixture & probes ONLY).

NEVER reads or transmits data/private/Harf_Reference/.
All raw responses & cost ledger live in gitignored local_cache/m4_experiments/.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from evaluation.experiments.budget_cache import ExperimentCacheAndLedger  # noqa: E402

from app.config import Settings  # noqa: E402
from app.engine.baselines import transliterate  # noqa: E402
from app.engine.models import TransliterationConfig, TransliterationMethod  # noqa: E402
from app.linguistics.lexicon import UrduLexicon  # noqa: E402
from app.providers.sarvam import SarvamClient, SarvamProviderError  # noqa: E402

CACHE_DIR = PROJECT_ROOT / "local_cache" / "m4_experiments"
LEXICON_PATH = PROJECT_ROOT / "data" / "lexicon" / "seed_urdu_lexicon.json"
DEV_SHER_PATH = PROJECT_ROOT / "data" / "fixtures" / "dev_sher.json"
PROBES_PATH = PROJECT_ROOT / "evaluation" / "experiments" / "dev_probes.json"
MAX_M4_BUDGET_INR = 10.0


def _cached_run(
    cache: ExperimentCacheAndLedger,
    provider: SarvamClient,
    lexicon: UrduLexicon,
    *,
    tag: str,
    text: str,
    method: TransliterationMethod,
    model_id: str = "sarvam-105b",
    reasoning_effort: str = "none",
    max_tokens: int = 700,
) -> dict[str, Any]:
    key = cache.make_key(
        {
            "tag": tag,
            "method": method.value,
            "model": model_id,
            "reasoning_effort": reasoning_effort,
            "max_tokens": max_tokens,
            "text": text,
        }
    )
    if method in {
        TransliterationMethod.E2,
        TransliterationMethod.E3A,
        TransliterationMethod.E3B,
    }:
        hit = cache.get(key)
        if hit is not None:
            return hit
        cache.check_preflight(0.05)

    cfg = TransliterationConfig(
        model_id=model_id,
        reasoning_effort=reasoning_effort,
        max_tokens=max_tokens,
        allow_live=True,
        max_cost_inr=MAX_M4_BUDGET_INR,
    )
    res = transliterate(
        text,
        method,
        cfg,
        lexicon=lexicon,
        provider=provider,
        experiment_id=tag,
    )
    payload = res.model_dump(mode="json")
    if method in {
        TransliterationMethod.E2,
        TransliterationMethod.E3A,
        TransliterationMethod.E3B,
    }:
        cache.record_call(
            experiment_id=tag,
            method=method.value,
            model_id=res.model_id or model_id,
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            reasoning_tokens=res.reasoning_tokens,
            estimated_cost_inr=res.estimated_cost_inr,
            latency_ms=res.latency_ms,
            status=res.status,
            cached=False,
        )
        if res.status == "ok":
            cache.put(key, payload)
    return payload


def _summarise_method(rows: list[dict[str, Any]]) -> dict[str, Any]:
    lats = [float(r["latency_ms"]) for r in rows if r.get("latency_ms", 0) >= 0]
    return {
        "count": len(rows),
        "ok": sum(1 for r in rows if r["status"] == "ok"),
        "warnings_total": sum(len(r.get("validation_warnings", [])) for r in rows),
        "input_tokens": sum(int(r.get("input_tokens", 0)) for r in rows),
        "output_tokens": sum(int(r.get("output_tokens", 0)) for r in rows),
        "reasoning_tokens": sum(int(r.get("reasoning_tokens", 0)) for r in rows),
        "estimated_cost_inr": round(sum(float(r.get("estimated_cost_inr", 0.0)) for r in rows), 6),
        "avg_latency_ms": round(statistics.mean(lats), 2) if lats else 0.0,
        "median_latency_ms": round(statistics.median(lats), 2) if lats else 0.0,
    }


def main() -> int:
    settings = Settings()
    if not settings.has_sarvam_api_key:
        print("ERROR: SARVAM_API_KEY missing.", file=sys.stderr)
        return 2

    lexicon = UrduLexicon.from_json(LEXICON_PATH)
    provider = SarvamClient(settings)
    cache = ExperimentCacheAndLedger(CACHE_DIR, max_budget_inr=MAX_M4_BUDGET_INR)

    dev_sher = json.loads(DEV_SHER_PATH.read_text(encoding="utf-8"))
    sher_text = str(dev_sher["input_urdu"])
    probes = json.loads(PROBES_PATH.read_text(encoding="utf-8"))["probes"]

    # Stage 1: authoritative public dev_sher across E0, E1, E2, E3a, E3b
    stage1: dict[str, dict[str, Any]] = {}
    for m in [
        TransliterationMethod.E0,
        TransliterationMethod.E1,
        TransliterationMethod.E2,
        TransliterationMethod.E3A,
        TransliterationMethod.E3B,
    ]:
        stage1[m.value] = _cached_run(
            cache,
            provider,
            lexicon,
            tag=f"stage1_dev_sher_{m.value}",
            text=sher_text,
            method=m,
            reasoning_effort="none",
            max_tokens=800,
        )

    # Stage 2: 16 original dev probes across E0, E1, E2, E3a, E3b
    stage2: dict[str, list[dict[str, Any]]] = {
        m.value: []
        for m in [
            TransliterationMethod.E0,
            TransliterationMethod.E1,
            TransliterationMethod.E2,
            TransliterationMethod.E3A,
            TransliterationMethod.E3B,
        ]
    }
    for probe in probes:
        pid = str(probe["id"])
        ptxt = str(probe["urdu"])
        for m in [
            TransliterationMethod.E0,
            TransliterationMethod.E1,
            TransliterationMethod.E2,
            TransliterationMethod.E3A,
            TransliterationMethod.E3B,
        ]:
            stage2[m.value].append(
                _cached_run(
                    cache,
                    provider,
                    lexicon,
                    tag=f"stage2_{pid}_{m.value}",
                    text=ptxt,
                    method=m,
                    reasoning_effort="none",
                    max_tokens=600,
                )
            )

    # Stage 3: reasoning_effort="low" vs "none" on dev_sher + P01 + P06
    stage3: list[dict[str, Any]] = []
    for label, txt in [
        ("dev_sher", sher_text),
        ("P01", probes[0]["urdu"]),
        ("P06", probes[5]["urdu"]),
    ]:
        for m in [TransliterationMethod.E2, TransliterationMethod.E3A]:
            stage3.append(
                _cached_run(
                    cache,
                    provider,
                    lexicon,
                    tag=f"stage3_low_{label}_{m.value}",
                    text=txt,
                    method=m,
                    reasoning_effort="low",
                    max_tokens=1400,
                )
            )

    # Optional Pilot A: Sarvam Prism on 4 boundary probes
    prism_cases = [
        ("P01", "جنبش لب", "جنبش", "لب", "IZAFAT"),
        ("P03", "دل شاد", "دل", "شاد", "COMPOUND"),
        ("P04", "شب و روز", "شب", "روز", "ATF"),
        ("P09", "کتاب میز پر ہے", "کتاب", "میز", "SPACE"),
    ]
    prism_results: list[dict[str, Any]] = []
    for pid, phrase, left, right, expected in prism_cases:
        pkey = cache.make_key({"pilot": "prism", "pid": pid, "phrase": phrase})
        hit = cache.get(pkey)
        if hit is not None:
            prism_results.append(hit)
            continue
        cache.check_preflight(0.01)
        try:
            pres = provider.decide(
                state=f"Urdu phrase: {phrase}\nBoundary between '{left}' and '{right}'.",
                questions={
                    "boundary": {
                        "type": "choice",
                        "instructions": (
                            f"Which grammatical boundary joins '{left}' and '{right}' "
                            "in classical Urdu?"
                        ),
                        "criteria": {
                            "IZAFAT": "Persian Ezafe/Izafat linking modifier (-e-).",
                            "COMPOUND": "Hyphenated compound without -e-.",
                            "ATF": "Waw-e-Atf construction (-o-) via written و.",
                            "SPACE": "Ordinary word separation with no connector.",
                        },
                    }
                },
                experiment_id=f"pilot_prism_{pid}",
            )
            entry = {
                "pid": pid,
                "phrase": phrase,
                "expected": expected,
                "status": "ok",
                "answers": pres.answers,
                "input_tokens": pres.usage.input_tokens,
                "estimated_cost_inr": pres.usage.estimated_cost_inr or 0.0,
                "latency_ms": pres.usage.latency_ms,
            }
            cache.record_call(
                experiment_id=f"pilot_prism_{pid}",
                method="prism",
                model_id=pres.model,
                input_tokens=pres.usage.input_tokens,
                output_tokens=0,
                reasoning_tokens=0,
                estimated_cost_inr=pres.usage.estimated_cost_inr or 0.0,
                latency_ms=pres.usage.latency_ms,
                status="ok",
                cached=False,
            )
            cache.put(pkey, entry)
            prism_results.append(entry)
        except SarvamProviderError as exc:
            entry = {
                "pid": pid,
                "phrase": phrase,
                "expected": expected,
                "status": "error",
                "error_type": exc.error_type,
                "status_code": exc.status_code,
                "message": str(exc),
            }
            prism_results.append(entry)

    # Optional Pilot B: Token Factory secondary model (deepseekv4.1-flash-1017)
    tf_results: list[dict[str, Any]] = []
    for label, txt in [
        ("dev_sher", sher_text),
        ("P01", probes[0]["urdu"]),
        ("P06", probes[5]["urdu"]),
    ]:
        tf_results.append(
            _cached_run(
                cache,
                provider,
                lexicon,
                tag=f"pilot_tf_{label}_e2",
                text=txt,
                method=TransliterationMethod.E2,
                model_id="deepseekv4.1-flash-1017",
                reasoning_effort="none",
                max_tokens=800,
            )
        )

    summary = {
        "spent_total_inr_ex_gst": cache.spent_inr(),
        "budget_ceiling_inr": MAX_M4_BUDGET_INR,
        "stage1_dev_sher": {
            k: {
                "status": v["status"],
                "devanagari": v["devanagari"],
                "roman": v["roman"],
                "raw_devanagari": v.get("raw_devanagari"),
                "raw_roman": v.get("raw_roman"),
                "warnings": v["validation_warnings"],
                "unresolved": v["unresolved_tokens"],
                "latency_ms": v["latency_ms"],
                "in": v["input_tokens"],
                "out": v["output_tokens"],
                "rsn": v["reasoning_tokens"],
                "cost_inr": v["estimated_cost_inr"],
            }
            for k, v in stage1.items()
        },
        "stage2_probes_summary": {k: _summarise_method(v) for k, v in stage2.items()},
        "stage3_low_reasoning_summary": _summarise_method(stage3),
        "stage3_low_reasoning_items": [
            {
                "status": r["status"],
                "method": r["method"],
                "devanagari": r["devanagari"],
                "roman": r["roman"],
                "warnings": r["validation_warnings"],
                "in": r["input_tokens"],
                "out": r["output_tokens"],
                "rsn": r["reasoning_tokens"],
                "latency_ms": r["latency_ms"],
                "cost_inr": r["estimated_cost_inr"],
            }
            for r in stage3
        ],
        "prism_pilot": prism_results,
        "token_factory_pilot": [
            {
                "status": r["status"],
                "model": r["model_id"],
                "devanagari": r["devanagari"],
                "roman": r["roman"],
                "warnings": r["validation_warnings"],
                "in": r["input_tokens"],
                "out": r["output_tokens"],
                "latency_ms": r["latency_ms"],
                "cost_inr": r["estimated_cost_inr"],
            }
            for r in tf_results
        ],
    }
    out_path = CACHE_DIR / "m4_summary.json"
    out_path.write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
