"""Windows-PowerShell-friendly CLI to run and compare Harf baselines (E0–E3b).

Examples:
    .venv\\Scripts\\python.exe -X utf8 -m evaluation.run_baseline --method e0 --text "جنبش لب"
    .venv\\Scripts\\python.exe -X utf8 -m evaluation.run_baseline --method e1 --text "جنبش لب"
    .venv\\Scripts\\python.exe -X utf8 -m evaluation.run_baseline --method compare --offline
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import Settings  # noqa: E402
from app.engine.baselines import transliterate  # noqa: E402
from app.engine.models import TransliterationConfig, TransliterationMethod, TransliterationResult  # noqa: E402
from app.linguistics.lexicon import UrduLexicon  # noqa: E402
from app.providers.sarvam import SarvamClient  # noqa: E402
from evaluation.experiments.budget_cache import BudgetExceededError, ExperimentCacheAndLedger  # noqa: E402

DEFAULT_LEXICON = PROJECT_ROOT / "data" / "lexicon" / "seed_urdu_lexicon.json"
DEFAULT_CACHE_DIR = PROJECT_ROOT / "local_cache" / "m4_experiments"


def _load_source_text(args: argparse.Namespace) -> str:
    if args.text:
        return str(args.text)
    if args.input:
        return Path(args.input).read_text(encoding="utf-8").strip("\r\n")
    if args.fixture:
        data = json.loads(Path(args.fixture).read_text(encoding="utf-8"))
        return str(data["input_urdu"])
    raise SystemExit("Provide one of --text, --input, or --fixture.")


def _run_one(
    source_text: str,
    method: TransliterationMethod,
    args: argparse.Namespace,
    lexicon: UrduLexicon,
    provider: SarvamClient | None,
    cache: ExperimentCacheAndLedger,
) -> TransliterationResult:
    cfg = TransliterationConfig(
        model_id=args.model,
        reasoning_effort=args.reasoning_effort,
        max_tokens=args.max_tokens,
        offline=args.offline or not args.live,
        allow_live=bool(args.live and not args.offline),
        max_cost_inr=args.max_cost_inr,
    )
    use_cache = method in {
        TransliterationMethod.E2,
        TransliterationMethod.E3A,
        TransliterationMethod.E3B,
    }
    cache_key = cache.make_key(
        {
            "method": method.value,
            "model": cfg.model_id or "sarvam-105b",
            "reasoning_effort": cfg.reasoning_effort,
            "max_tokens": cfg.max_tokens,
            "source_text": source_text,
        }
    )
    if use_cache and not args.no_cache:
        hit = cache.get(cache_key)
        if hit is not None:
            res = TransliterationResult.model_validate(hit)
            return res.model_copy(update={"cached": True})

    if use_cache and cfg.allow_live:
        cache.check_preflight(0.05)  # conservative preflight reservation per call

    res = transliterate(
        source_text,
        method,
        cfg,
        lexicon=lexicon,
        provider=provider,
        experiment_id=f"cli_{method.value}",
    )

    if use_cache and cfg.allow_live and res.status != "skipped_offline":
        cache.record_call(
            experiment_id=f"cli_{method.value}",
            method=method.value,
            model_id=res.model_id or (cfg.model_id or "sarvam-105b"),
            input_tokens=res.input_tokens,
            output_tokens=res.output_tokens,
            reasoning_tokens=res.reasoning_tokens,
            estimated_cost_inr=res.estimated_cost_inr,
            latency_ms=res.latency_ms,
            status=res.status,
            cached=False,
        )
        if res.status == "ok":
            cache.put(cache_key, res.model_dump(mode="json"))
    return res


def _print_result(res: TransliterationResult) -> None:
    print(
        f"=== Method: {res.method.value.upper()} | Status: {res.status} | Cached: {res.cached} ==="
    )
    print(f"Original Urdu : {res.source_text}")
    print(f"Devanagari    : {res.devanagari}")
    print(f"Roman Urdu    : {res.roman}")
    if res.model_id:
        print(f"Model / Prompt: {res.model_id} / {res.prompt_version}")
    if res.unresolved_tokens:
        print(f"Unresolved    : {', '.join(res.unresolved_tokens)}")
    if res.validation_warnings:
        print(f"Warnings      : {', '.join(res.validation_warnings)}")
    print(
        f"Latency / Cost: {res.latency_ms:.2f} ms | "
        f"in={res.input_tokens} out={res.output_tokens} rsn={res.reasoning_tokens} | "
        f"est=₹{res.estimated_cost_inr:.6f}"
    )
    print()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Harf M4 baseline transliteration CLI")
    parser.add_argument(
        "--method",
        choices=["e0", "e1", "e2", "e3a", "e3b", "compare"],
        required=True,
    )
    parser.add_argument("--text")
    parser.add_argument("--input")
    parser.add_argument("--fixture")
    parser.add_argument("--lexicon", default=str(DEFAULT_LEXICON))
    parser.add_argument("--cache-dir", default=str(DEFAULT_CACHE_DIR))
    parser.add_argument("--model", default="sarvam-105b")
    parser.add_argument("--reasoning-effort", default="none")
    parser.add_argument("--max-tokens", type=int, default=600)
    parser.add_argument("--max-cost-inr", type=float, default=10.0)
    parser.add_argument(
        "--live", action="store_true", help="Explicitly opt in to live Sarvam API calls"
    )
    parser.add_argument("--offline", action="store_true", help="Force offline mode")
    parser.add_argument("--no-cache", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)

    source_text = _load_source_text(args)
    lexicon = UrduLexicon.from_json(Path(args.lexicon))
    cache = ExperimentCacheAndLedger(Path(args.cache_dir), max_budget_inr=args.max_cost_inr)

    settings = Settings()
    provider: SarvamClient | None = None
    if args.live and not args.offline:
        if not settings.has_sarvam_api_key:
            print("ERROR: SARVAM_API_KEY is not configured for --live mode.", file=sys.stderr)
            return 2
        provider = SarvamClient(settings)

    methods = (
        [
            TransliterationMethod.E0,
            TransliterationMethod.E1,
            TransliterationMethod.E2,
            TransliterationMethod.E3A,
            TransliterationMethod.E3B,
        ]
        if args.method == "compare"
        else [TransliterationMethod(args.method)]
    )

    try:
        results = [_run_one(source_text, m, args, lexicon, provider, cache) for m in methods]
    except BudgetExceededError as exc:
        print(f"BUDGET_BLOCKED: {exc}", file=sys.stderr)
        return 3

    if args.as_json:
        payload = [r.model_dump(mode="json") for r in results]
        print(json.dumps(payload if len(payload) > 1 else payload[0], ensure_ascii=False, indent=2))
    else:
        for res in results:
            _print_result(res)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
