# Decision Log

| Date | ID | Decision | Rationale |
| --- | --- | --- | --- |
| 2026-12-25 | D001 | Use `uv` + Python 3.12 local `.venv` with `uv.lock` | Only `uv` provides real Python 3.12 on this machine (`python.exe` is an MS Store stub); reproducible lockfile. |
| 2026-12-25 | D002 | Use official `sarvamai` SDK (`0.1.52`) `client.chat.completions_v2` | Verified present in installed SDK; matches `POST /v2/chat/completions` for `sarvam-105b` and Token Factory models. |
| 2026-12-25 | D003 | Do not use standalone `/transliterate` endpoint | `docs.sarvam.ai` confirms `/transliterate` does **not** support `ur-IN`. |
| 2026-12-25 | D004 | Keep `sarvam-prism` marked unverified for Urdu | `docs.sarvam.ai` lists English, 10 Indian languages, and Hinglish; requires empirical test in M4. |
| 2026-12-25 | D005 | Avoid empty placeholder directories/modules | Keep M0 lean and maintainable; add `engine/`, `linguistics/`, `services/` in M2/M5 with real code. |
| 2026-12-25 | D006 | Place project-local skills in `.agents/skills/` | Confirmed as Antigravity's native workspace skill discovery path (`agy-customizations` docs). |
| 2026-12-25 | D007 | Gate live API tests with `@pytest.mark.live` (deselected by default) | Ensures offline CI and routine tests never spend credits or require secrets. |
| 2026-12-25 | D008 | Replace Vue 3 with React 19 + TS + Vite + Tailwind v4 + Lucide + Vitest/RTL | Architecture amendment superseding Vue instructions; preserves strict TS, native `fetch`, literary design, and zero Redux/SSR overhead. |
| 2026-12-25 | D009 | Expose `reasoning_effort`, `finish_reason`, and `reasoning_tokens` in Sarvam wrapper | Live `sarvam-105b` smoke tests showed default/`low` reasoning consumes up to 349 tokens before text output; `none` returned clean `stop` in 563.72 ms at ₹0.001621. |
| 2026-12-25 | D010 | Defer breaking major dev-tool upgrades (`vitest@5.1.2`, `jsdom@31.3.0`) past M0 | `npm audit --omit=dev` shows 0 production vulnerabilities; all 5 advisories are in dev/test packages with no non-breaking fixes (`--force` avoided). |
| 2026-12-25 | D011 | Approve existing 1,100 Sarvam credits across all Sarvam models/products; prohibit extra paid external APIs | Allows evidence-driven evaluation of `sarvam-105b`, `sarvam-prism`, Token Factory (`deepseekv4.1-flash-1017`, `glm5.3-flash`), and future Document AI without extra spend. |
| 2026-12-25 | D012 | Adopt combined structured token + phonemic/orthographic IR with separate 5-class boundary enum | Preserves raw offsets, Rekhta-style markers (`vaj.h`, `ā.īne`), compound vs Izāfat separation, alternatives, and deterministic dual-script rendering (`docs/research/05_architecture_recommendation.md`). |
| 2026-12-25 | D013 | Keep linguistic accuracy as top priority; model selection evidence-driven; prosody experimental (P2) | Prevents thin-LLM shortcuts, avoids arbitrary scoring weights, and prevents GPL-3.0 `aruuz-nigar` vendoring (`docs/research/04_prosody_feasibility.md`). |
| 2026-12-25 | D014 | Human project owner retains exclusive control of all external hackathon submissions and posts | Enforces operational safety and zero automated external communication. |
| 2026-12-25 | D015 | Lock four-layer data separation and zero-based half-open Unicode code-point spans in M2 IR | Separates immutable `raw_text`, `lookup_key`, `phonemic_reading`, and target scripts; documents JS UTF-16 conversion contract (`docs/linguistic_specification.md`, `backend/app/schemas/ir.py`). |
| 2026-12-25 | D016 | Keep written `و` traceable via `connector_token_id` and validate boundary line ownership strictly | Preserves exact source spans for `ATF` links and prevents accidental cross-line links; schema validates structure only, never pronunciation correctness. |
| 2026-12-25 | D017 | Confirm `qmmughal/urdu-open-lexicon` (`CC BY-SA 4.0`, Kaikki/Wiktionary provenance) & defer bulk import | Licence/provenance confirmed publicly; bulk import and classical poetry quality check deferred until M3/M5. |
