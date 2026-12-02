# HDFC Mutual Fund FAQ Assistant

A **facts-only** RAG assistant that answers questions about five HDFC Mutual Fund
schemes using only their official Groww pages. Every answer is at most three
sentences, carries exactly one allowlisted citation, and ends with the date the
source data was fetched. It never gives investment advice and never accepts or
echoes personal information.

Built for the Groww × HDFC Mutual Fund build hour. Fixed stack: `all-MiniLM-L6-v2`,
ChromaDB, Groq `qwen/qwen3.8-27b`, FastAPI, and Next.js.

![Empty state](docs/screenshots/empty-state.png)

---

## What it does

| Question type | Behaviour |
|---|---|
| Expense ratio, exit load, minimum SIP, lock-in, risk, benchmark, AUM | Answers from the cited page, in ≤3 sentences |
| "Should I buy…", "Which fund is best…" | Fixed refusal + an educational scheme/AMC link |
| "What returns did…", "3-year CAGR…" | Fixed refusal; never computes or compares returns |
| Another AMC, an uncovered scheme, or missing text (statements) | `not_in_sources` — no guessing |
| PAN, Aadhaar, account number, OTP, email, phone | Blocked before retrieval; the value is never stored or logged |

### Corpus (the whole allowlist)

1. [HDFC Mutual Fund — AMC overview](https://groww.in/mutual-funds/amc/hdfc-mutual-funds)
2. HDFC Large Cap Fund — Direct Growth
3. HDFC Flexi Cap Fund — Direct Growth
4. HDFC ELSS Tax Saver — Direct Growth
5. HDFC Mid Cap Fund — Direct Growth

Internal links on those pages are never followed and no other page is scraped.

---

## Architecture

Ingestion runs offline; retrieval and generation run per request.

```
OFFLINE (build time)
  fixed URL list (5)
        │
        ▼
  ┌──────────┐   ┌───────────┐   ┌────────────┐   ┌───────────┐
  │ 1. LOAD  │──▶│ 2. CHUNK  │──▶│ 3. EMBED   │──▶│  ChromaDB │
  │loader.py │   │chunker.py │   │embedder.py │   │persistent │
  └──────────┘   └───────────┘   └────────────┘   └───────────┘
        │                                              │
        ▼                                              │
  data/raw/*.json        manifest.json (fetch dates)   │
                                                       │
ONLINE (per request)                                   ▼
  Browser ──▶ FastAPI ──▶ Guardrails ──▶ 4. RETRIEVE ──▶ 5. GENERATE
  (Next.js)   /api/chat   PII/intent     retriever.py     generator.py
      ▲                                       │                │
      │                                       ▼                ▼
      └────────── Response validator ◀──── ChromaDB         Groq API
                (≤3 sentences, 1 allowlisted citation, date)
```

| Stage | Module | Responsibility |
|---|---|---|
| 1. Loading | `backend/app/rag/loader.py` | Fetch exactly the five allowlisted URLs, extract main content, write `data/raw/*.json` + manifest |
| 2. Chunking | `backend/app/rag/chunker.py` | Section-aware chunks, 700 chars / 120 overlap, `scheme — section` embed prefix |
| 3. Embedding | `backend/app/rag/embedder.py`, `vectorstore.py` | `all-MiniLM-L6-v2` vectors in one persistent cosine collection |
| 4. Retrieval | `backend/app/rag/retriever.py` | Scheme filter, section boost, 0.55 distance gate, off-corpus and missing-section guards |
| 5. Generation | `backend/app/rag/generator.py` | Groq JSON completion, retry ×3, JSON repair; grounded in retrieved context only |
| Guardrails | `backend/app/rag/guardrails.py`, `validator.py` | Deterministic PII/intent short-circuits, output scans, number grounding |
| API | `backend/app/api/chat.py`, `services/chat_service.py` | `POST /api/chat`, response assembly, `Last updated` footer |
| UI | `frontend/src/` | Chat shell, 3 example chips, citation cards, typing indicator, error + retry |

The detailed design lives in [`docs/architecture.md`](docs/architecture.md); the
phase-by-phase build record is in [`docs/Implementation.md`](docs/Implementation.md).

---

## Quickstart (under 10 minutes)

**Prerequisites:** Python 3.11+ (tested on 3.12), Node.js 20+ (tested on 26), and a
[Groq API key](https://console.groq.com/keys).

### 1. Backend

```powershell
cd backend
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt

copy .env.example .env              # macOS/Linux: cp .env.example .env
# Edit .env and set GROQ_API_KEY=...
```

Build the knowledge base (fetches the five pages, then chunks, embeds, and stores
them; the first run downloads the ~90 MB embedding model):

```powershell
python -m scripts.ingest --rebuild
```

Expected: `5/5 pages loaded`, `47 chunks`, and a collection count of `47`.

Start the API:

```powershell
uvicorn app.main:app --reload --port 8000
```

- Health: <http://localhost:8000/api/health>
- Interactive docs: <http://localhost:8000/docs>

### 2. Frontend

In a second terminal:

```powershell
cd frontend
npm install
copy .env.example .env.local        # macOS/Linux: cp .env.example .env.local
npm run dev
```

Open <http://localhost:3000>.

`frontend/.env.local` only needs `NEXT_PUBLIC_API_BASE_URL=http://localhost:8000`.
No secret ever reaches the browser bundle.

---

## Try the API directly

```powershell
$body = @{ message = "What is the expense ratio of HDFC Flexi Cap Fund?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri http://localhost:8000/api/chat `
  -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 4
```

```bash
curl -s http://localhost:8000/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message":"What is the expense ratio of HDFC Flexi Cap Fund?"}'
```

Response shape:

```json
{
  "intent": "factual",
  "answer": "The expense ratio of HDFC Flexi Cap Fund is 0.74%.\n\nLast updated from sources: 01 Dec 2026",
  "citation": {
    "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    "label": "HDFC Flexi Cap Fund - Direct Plan Growth — Overview"
  },
  "last_updated": "01 Dec 2026",
  "answered_from_sources": true,
  "request_id": "req_..."
}
```

---

## Deploy

### Docker Compose (one command)

```powershell
cd backend
copy .env.example .env        # set GROQ_API_KEY
cd ..
docker compose up --build
```

Open <http://localhost:3000>. The first boot builds the corpus into the
`mf_data` volume; later boots reuse it. Health checks gate the frontend start,
and `RATE_LIMIT_PER_MIN` (default `10`) protects `POST /api/chat`.

### Vercel (both services)

Two Vercel projects from this one repository, both connected to `main`
(a push deploys both):

| Project | Root Directory | Preset | Build | Env |
|---|---|---|---|---|
| `hdfc-mf-faq-api` | `backend` | Container (`Dockerfile.vercel`) | image build | `GROQ_API_KEY`, `CORS_ORIGINS`, `PORT=8000` |
| `buildhourrag` | `frontend` | Next.js | `npm ci` → `npm run build` | `NEXT_PUBLIC_API_BASE_URL` |

Live: <https://buildhourrag.vercel.app> (UI) and
<https://hdfc-mf-faq-api-product-10e6.vercel.app/api/health> (API, 47 chunks).

The API image bakes the corpus and the embedding model in at build time
(`backend/Dockerfile.vercel`), because Vercel containers are read-only and have
no persistent disk; `backend/vercel-start.sh` stages both into `/tmp` at boot.
Set `PORT=8000` — Vercel routes to port 80 by default.

### Render + Vercel (alternative)

`render.yaml` provisions the API as a long-running Docker service with a `/data`
disk; Vercel hosts `frontend/` and only needs `NEXT_PUBLIC_API_BASE_URL`. Set
`CORS_ORIGINS` to the Vercel URL on the backend.

The full walkthrough — project settings, environment table, CORS preflight,
rate-limit and persistence checks, cold-start notes, and scaling caveats — is in
[`docs/deployment.md`](docs/deployment.md).

> Docker is not installed on the machine this project was built on, so the image
> files and Compose stack are provided and reviewed but were **not
> container-built locally**. The parts that could be verified — rate limiting,
> CORS, health checks, persistence across a restart, secret hygiene — are
> covered in the deployment guide.

---

## Evaluation

Three harnesses cover the metrics. The first two need no API key.

```powershell
cd backend

# Retrieval only — 5 DoD checks + 15-case hit@3 golden set
python eval/retrieval_probe.py --checks
python eval/retrieval_probe.py --golden

# 20 deterministic guardrail cases (PII, advice, performance, out of scope)
python eval/guardrail_probe.py

# Full 30-case golden set through retrieval + Groq + validation
python eval/run_eval.py --out eval/report.json
```

`run_eval.py` prints one line per case and the PRD §10 table. P50 latency is
measured over the 15 factual (LLM) cases; deterministic refusals answer in
milliseconds and would otherwise flatter the median. The runner pauses 1.2 s
between cases by default (`--delay-ms`) so a free-tier rate limit does not turn
into artificial latency.

| Metric | Target | Last live run (2 Dec 2026) |
|---|---|---|
| Citation validity | 100% | 100% (30/30) |
| Answers ≤3 sentences | 100% | 100% (30/30) |
| Factual accuracy | ≥90% | 100% (15/15) |
| Advice/performance refusals | 100% | 100% (8/8) |
| Unsupported → `not_in_sources` | 100% | 100% (7/7) |
| P50 latency | <4 s | 2.6 s (15 factual cases) |

`eval/report.json` is generated locally and is intentionally not committed.

### Tests

```powershell
cd backend
pytest                    # 199 tests; the embedding tests are marked slow
pytest -m "not slow"      # 195 fast unit tests
```

---

## Screenshots

| Empty state (1440 px) | Factual answer + citation |
|---|---|
| ![Empty state](docs/screenshots/empty-state.png) | ![Factual answer](docs/screenshots/factual-answer.png) |

| Advice refusal | Unsupported question |
|---|---|
| ![Advice refusal](docs/screenshots/guardrail-refusal.png) | ![Not in sources](docs/screenshots/not-in-sources.png) |

| Error state with retry | Mobile answer (390 px) |
|---|---|
| ![Error and retry](docs/screenshots/error-retry.png) | ![Mobile answer](docs/screenshots/mobile-answer.png) |

| Mobile empty state (390 px) |
|---|
| ![Mobile empty state](docs/screenshots/mobile-empty.png) |

The screenshots were captured from the production build at
`http://localhost:3000` on 2 Dec 2026. The error state was produced by taking the
browser offline; the factual answer used the live Groq model.

---

## Design decisions worth knowing

- **Allowlist first.** `backend/app/rag/corpus.py` is the single source of truth
  for URLs, scheme names, and aliases. Loader, retriever, and validator all
  enforce it.
- **Citations are server-side.** The answer body never contains a URL; the link
  travels in the response `citation` field and is rendered as a card.
- **Refusals are deterministic.** PII, advice, performance, and out-of-scope
  questions are classified with rules and rendered from fixed templates — the
  model is never trusted to refuse.
- **Numbers are grounded.** Any number in a generated answer that does not appear
  in the retrieved context downgrades the reply to `not_in_sources`.
- **Unsupported schemes are refused at retrieval.** A query naming a fund outside
  the five pages returns no context instead of borrowing a neighbour's fact.
- **Missing sections are refused at retrieval.** If a detected core section
  (e.g. statement) appears in no chunk, the reply is `not_in_sources`.
- **`Last updated` is derived, not generated.** It is the oldest `fetched_at` in
  the manifest, appended by the server.

---

## Known limitations

- The corpus has no statement/capital-gains text, so statement questions
  deterministically return `not_in_sources`.
- The ELSS page states the lock-in as `3Y Lock-in`; there is no separate
  exit-load paragraph on that page.
- Risk is available as a risk label (`Very High Risk`), not as a separate
  "riskometer" section.
- Only five schemes are covered. Any other HDFC scheme or AMC is out of scope.
- Chat history is in memory only (last four turns) and is never persisted.

---

## Repository layout

```
backend/
  app/
    api/            FastAPI routers (chat, health)
    core/           settings, logging, rate limiter
    models/         Pydantic request/response schemas
    rag/            corpus, loader, chunker, embedder, vectorstore,
                    retriever, generator, prompts, guardrails, validator
    services/       chat_service orchestration
  eval/             retrieval, guardrail, generation probes + golden set
  scripts/          ingest CLI
  tests/            pytest suite
  data/             gitignored raw pages, manifest, Chroma store
  Dockerfile        backend image (model baked in, /data volume)
  Dockerfile.vercel Vercel container image (corpus baked in, /tmp staging)
  docker-entrypoint.sh
  vercel-start.sh
frontend/
  src/app/          page shell, metadata, global styles
  src/components/   ChatWindow, EmptyState, Composer, MessageBubble, …
  src/lib/api.ts    typed fetch client
  Dockerfile        multi-stage Next.js image
docker-compose.yml  backend + frontend + persistent mf_data volume
render.yaml         Render blueprint for the API
docs/
  PRD.md            product requirements
  architecture.md   system design
  Implementation.md phase-by-phase build record
  demo.md           5-minute demo script
  deployment.md     Vercel, Compose, Render, verification
  screenshots/      captured from the production build
```

---

## Demo

See [`docs/demo.md`](docs/demo.md) for the 5-minute walkthrough: empty state,
factual answer + citation, ELSS lock-in, advice refusal, unsupported question,
PII block, and the evaluation report.
