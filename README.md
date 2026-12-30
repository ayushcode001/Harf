<div align="center">

# Harf · حرف · हर्फ़

**One language. Three scripts.**

Read Urdu poetry in Devanagari or Roman Urdu, with the original Nastaliq alongside it.

[**Open Harf**](https://harf-production-7388a5e3.up.railway.app/) · [Quick start](#quick-start) · [Results](#results) · [Deployment](#deployment)

[![CI](https://github.com/ayushcode001/Harf/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/ayushcode001/Harf/actions/workflows/ci.yml)

<img src="demo_assets/Harf-Desktop.png" alt="Harf in light mode with an Urdu text editor beneath a Devanagari couplet, framed by a tulip and a bulbul" width="100%">

</div>

## Why Harf

You can know a ghazal by heart and still struggle to read it on the page. Urdu often leaves short vowels unwritten. Even a familiar word like **میں** can sound different depending on the words around it.

| Urdu | Devanagari | Roman Urdu | Reading |
| ---: | --- | --- | --- |
| میں نے | मैं ने | maiñ ne | The speaker, “I” |
| دل میں | दिल में | dil meñ | A location, “in the heart” |
| دردِ دل | दर्द-ए-दिल | dard-e-dil | The linking vowel in an Izāfat |

These examples illustrate the reading choices Harf aims to make. The app transliterates the poem, keeping its Urdu vocabulary and line breaks. Readers can compare each line with the original and decide how to recite it.

## Read a poem

1. **Start with text or a page.** Paste a sher into Text, try the built-in example, or drop a PNG or JPEG into Page. Pasting a screenshot with **Ctrl+V** or **⌘V** opens a preview.
2. **Check the Urdu.** For an image, select **Extract Urdu** and correct any recognition errors. A missed space or dot can change both readings.
3. **Choose a mode.** Offline uses the server’s local lexicon. AI Hybrid, when enabled, sends the submitted Urdu to Sarvam for contextual reading.
4. **Read and export.** In the text reader, switch between stacked and line-by-line views, isolate a script, or adjust the type size. Page results can be downloaded as plain text or printable HTML.

<details>
<summary>Dark theme and mobile layout</summary>

<p align="center">
  <img src="demo_assets/Harf-Dark.png" alt="Desktop reader entry screen in dark mode" width="71%">
  <img src="demo_assets/Harf-Mobile.png" alt="Single-column Harf editor on a phone" width="21%">
</p>

The screenshots show the interface with AI Hybrid available. The live demo may run in Offline mode or require a password.

</details>

## How it works

The React client and FastAPI backend share one API. Text and reviewed scans converge on the same Urdu processing path.

```mermaid
flowchart TD
    T[Typed or pasted Urdu] --> S[Preserve lines and couplets]
    P[Page or screenshot] --> O[Tesseract Urdu or Sarvam Document AI]
    O --> R[Review and edit Urdu]
    R --> S
    S --> L[Offline lexical lookup]
    S --> H[AI Hybrid]
    H --> A[Model-first contextual reading]
    H --> B[Legacy candidate selection]
    L --> V[Assemble and check readings]
    A --> V
    B --> V
    V --> D[Urdu · Devanagari · Roman Urdu]
```

| Path | What it does |
| --- | --- |
| **Offline** | Uses the bundled [seed lexicon](data/lexicon/seed_urdu_lexicon.json) or a locally prepared SQLite lexicon. Unfamiliar words and implicit connectors can be difficult. |
| **AI Hybrid · A3** | Uses Sarvam Token Factory to produce both readings with poem context. Checks for malformed output, duplicate connectors and missing lines. A failed batch can receive one repair attempt. |
| **Legacy Hybrid · A0** | Selects among lexical candidates and grammatical links. Retained for comparison and rollback. |
| **Page OCR** | Runs Tesseract with Urdu language data on the server or, when explicitly enabled and selected, sends the image to Sarvam Document AI. |

A3 can process two couplets per batch with two batches in flight. The text stream delivers validated results in reading order using server-sent events. A bounded in-memory cache reuses complete results for matching context and settings. A3 reports line-level readings where token-level evidence is unavailable.

## Quick start

Install [Git](https://git-scm.com/), [uv](https://docs.astral.sh/uv/) and [Node.js 22](https://nodejs.org/). The text workflow runs without a Sarvam key.

**Terminal 1 · API**

```sh
git clone https://github.com/ayushcode001/Harf.git
cd Harf
uv sync --python 3.12 --frozen
uv run uvicorn app.main:app --app-dir backend --reload --host 127.0.0.1 --port 8000
```

**Terminal 2 · frontend**, from the repository root

```sh
npm --prefix frontend ci
npm --prefix frontend run dev
```

Open [localhost:5173](http://localhost:5173) and select **Try an Example → Transliterate**. Vite forwards `/api` to port 8000. Check [API health](http://127.0.0.1:8000/api/health) for available features.

<details>
<summary>Optional local OCR, lexicon and AI settings</summary>

For local OCR, install Tesseract with Urdu support. Put `urd.traineddata` in `local_cache/tessdata/` or set `TESSDATA_DIR` to its containing directory. Set `TESSERACT_CMD` if the executable is outside your PATH. Restart the backend and check `tesseract_urdu_ready`.

The seed lexicon is enough to start. To reproduce the larger local store, review the [licensing and import notes](docs/lexicon_integration.md) before running `uv run --with pyarrow python -X utf8 scripts/import_lexicon.py`.

For local AI features, copy [`.env.example`](.env.example) to `.env` only if the file does not already exist. Keep credentials on the server. Restart the API after changes.

| Setting | Purpose |
| --- | --- |
| `SARVAM_API_KEY` | Server-side credential for enabled Sarvam services |
| `ALLOW_LIVE_INFERENCE` | Set to `true` to enable AI Hybrid with a configured key |
| `ALLOW_DOCUMENT_OCR` | Separately enables Sarvam Document AI with a configured key |
| `HYBRID_STRATEGY` | Choose `model_first_a3` or `legacy_hybrid` |
| `A3_BATCH_STRATEGY` | Defaults to `B5` for bounded parallel batches |
| `A3_BATCH_SHERS` and `A3_MAX_CONCURRENCY` | Default to 2 each |
| `A3_CACHE_ENABLED` | Set to `false` to disable the A3 cache |
| `LEXICON_DB_PATH` | Optional SQLite store, default `local_cache/lexicon.sqlite3` |

The development API defaults to `legacy_hybrid`. The deployment entry point defaults to `model_first_a3`. Both external providers are off by default. Selecting a strategy alone does not enable paid calls.

</details>

## Results

On 14 synthetic development cases, the model-first approach matched both reference scripts exactly in **7 of 14 cases**. The difference between that result and word-level scores matters for poetry. A single vowel can change how an entire line is read.

| Measurement | Legacy A0 | Contextual A3 | Split-span A5 |
| --- | ---: | ---: | ---: |
| Whole cases exact in both scripts | 0/14 | **7/14** | 3/14 |
| Devanagari words exact | 80/120 | **115/120** | 66/120 |
| Roman words exact | 80/120 | **111/120** | 64/120 |
| Homographs correct | 6/8 | **8/8** | 7/8 |
| Provider calls | 67 | **14** | 16 |
| Total elapsed time | 26.30 s | **17.38 s** | 24.46 s |
| Estimated inference cost before GST | ₹0.394 | **₹0.150** | ₹0.451 |

The [live comparison](docs/model_first_live_results.md) used Sarvam Token Factory with `deepseekv4.1-flash-1017` on 22 lines. The timings cover the entire suite. The [later batching tests](docs/m10_a3_production_report.md) used a simulated provider.

An [earlier evaluation](docs/m9_6_reliability_results.md) of a different pipeline matched both scripts on 19 of 32 reviewed lines and 6 of 16 complete couplets. Both studies used development material. Accuracy on unfamiliar collections and recitation quality still need independent human evaluation.

## Deployment

[Harf on Railway](https://harf-production-7388a5e3.up.railway.app/) serves the frontend and API together. The production entry point is `python server.py`. It requires a built `frontend/dist` directory. The included Railpack recipe is configured to build the frontend from source and install Urdu OCR. The hosted demo was deployed from a prebuilt snapshot. Verify the source build before switching deployments.

- **Health checks** — Use `/ready` to check the running service and `/api/health` for capabilities.
- **Access** — Before enabling either paid feature, set `HARF_DEMO_PASSWORD` to a long random value in the service environment. The wrapper requires at least 16 characters and uses the username `harf` over HTTPS. Keep the password private.
- **Limits** — The demo wrapper allows 12 POST requests per minute and two simultaneous requests per process. A request can trigger multiple model calls. Set separate spending controls before widening access.
- **Privacy** — Offline runs on the server hosting Harf. Text and scans still travel to that server. Keep private poetry, credentials, raw datasets and local caches out of Git and deployment bundles.

## API and tests

| Method | Path | Purpose |
| --- | --- | --- |
| GET | `/api/health` | Available modes, OCR readiness and input limits |
| POST | `/api/transliterate` | Submit text and receive both readings |
| POST | `/api/transliterate/stream` | Receive progress and ordered text results |
| POST | `/api/ocr/extract` | Extract a single page from a multipart upload |
| POST | `/api/page/transliterate` | Process reviewed Urdu text as a page |

Try an offline request against the local API using the interactive [API docs](http://127.0.0.1:8000/docs) and this JSON body for `POST /api/transliterate`.

```json
{"text": "دل میں", "mode": "offline"}
```

Expected readings for this example are **दिल में** and **dil meñ**.

Run the offline checks from the repository root.

```sh
uv run ruff check backend scripts evaluation server.py
uv run ruff format --check backend scripts evaluation server.py
uv run pytest -q
npm --prefix frontend run lint
npm --prefix frontend test
npm --prefix frontend run build
```

## Further reading and credits

[Architecture](docs/architecture.md) · [Transliteration standard](docs/harf_transliteration_standard.md) · [Evaluation](evaluation/README.md) · [Decision log](docs/decision_log.md) · [Project state](PROJECT_STATE.md)

The optional [Urdu Open Lexicon](https://huggingface.co/datasets/qmmughal/urdu-open-lexicon) is licensed under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/). It draws on English Wiktionary through Kaikki.org and wiktextract, and on Urdu Wiktionary. The raw dataset and derived database remain local. See [resource provenance](docs/research/02_resource_inventory.md).

The landing page pairs EB Garamond, Gulzar and Tiro Devanagari Hindi with a Mughal-inspired tulip and bulbul. The bundled fonts include their [SIL Open Font License files](frontend/public/folio/).

**Aayushmaan Patel** · IIT Madras, Data Science and Applications<br>
Sarvam AI Year-End Hackathon 2026 · Resolution 01 — Read More Books
