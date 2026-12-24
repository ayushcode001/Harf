---
name: sarvam-integration
description: >-
  Guides verified Sarvam AI API integration (Sarvam 105B, Token Factory, Sarvam
  Prism), secret handling, timeouts, retry limits, usage accounting, and budget
  controls. Activate before adding or modifying any Sarvam provider code or
  running live API experiments.
---

# Sarvam AI Integration & Budget Rules

## Verify Before Coding
Consult `docs.sarvam.ai` before changing model IDs, endpoints, headers, or SDK
calls:
- Chat Completions V2: `POST https://api.sarvam.ai/v2/chat/completions` via
  `sarvamai` SDK `client.chat.completions_v2(...)`.
- Decisions API (`sarvam-prism`): `POST /v2/systemone` (`client.decisions.create`).
- Note: standalone `/transliterate` does **not** support `ur-IN`; `sarvam-prism`
  Urdu capability is unverified until empirically tested.

## Security & Secret Handling
- Load `SARVAM_API_KEY` server-side only (via `app.config.Settings` / `SecretStr`).
- Never expose keys in frontend code, browser requests, logs, headers, error
  messages, fixtures, docs, or Git history.
- Disable uncontrolled automatic retries (`max_retries=0`) and set explicit timeouts.

## Cost & Experiment Discipline
- Credit ceiling: **1,100 credits** (see `docs/budget.md`). Treat allocations as
  ceilings, not spending targets.
- Use mocked responses for ordinary unit tests and CI.
- Mark live tests `@pytest.mark.live` (opt-in only; deselected by default).
- Track provider, model ID, input/output tokens, estimated INR cost, timestamp,
  experiment ID, latency, and success without logging private user poetry.
