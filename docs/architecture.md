# Architecture — Mutual Fund FAQ Assistant (Groww × HDFC Mutual Fund)

| Field | Detail |
|---|---|
| **Document** | Technical Architecture |
| **Companion to** | `docs/PRD.md` v1.0 |
| **Status** | Implemented v1.0 incl. optional Phase 9 (container build unverified) |
| **Last Updated** | 02 Dec 2026 |

---

## 1. Architecture at a Glance

A two-tier application: a stateless **FastAPI** backend that owns the RAG pipeline, and a **React/Next.js** chat frontend. Ingestion (Loading → Chunking → Embedding) runs **offline** as a CLI pipeline; Retrieval → Generation runs **online** per request.

```
┌──────────────────────────────────────────────────────────────────┐
│                        OFFLINE (build time)                      │
│                                                                  │
│  Fixed URL list (5)                                              │
│        │                                                         │
│        ▼                                                         │
│  ┌───────────┐   ┌───────────┐   ┌────────────┐   ┌───────────┐  │
│  │ 1. LOAD   │──▶│ 2. CHUNK  │──▶│ 3. EMBED   │──▶│  ChromaDB │  │
│  │ loader.py │   │ chunker.py│   │ embedder.py│   │ persistent│  │
│  └───────────┘   └───────────┘   └────────────┘   └───────────┘  │
│        │                                                 │       │
│        ▼                                                 │       │
│  data/raw/*.json          manifest.json (fetch dates)    │       │
└──────────────────────────────────────────────────────────┼───────┘
                                                           │
┌──────────────────────────────────────────────────────────┼───────┐
│                        ONLINE (per request)              │       │
│                                                          ▼       │
│  Browser ──▶ FastAPI ──▶ Guardrails ──▶ 4. RETRIEVE ──▶ 5. GEN   │
│  (React)     /api/chat   (PII/intent)    retriever.py   generator│
│     ▲                                        │             │     │
│     │                                        ▼             ▼     │
│     └────────────── Response Validator ◀── ChromaDB     Groq API │
│                    (≤3 sentences, 1 citation, date)              │
└──────────────────────────────────────────────────────────────────┘
```

---

## 2. Technology Decisions

| Layer | Choice | Rationale |
|---|---|---|
| Frontend | Next.js 16 (App Router) + TypeScript + Tailwind CSS | Fast to build a polished, Claude-style chat UI; SSR not required but routing/build ergonomics are good. |
| Backend | Python 3.11 + FastAPI + Uvicorn | Native ecosystem for RAG (sentence-transformers, chromadb), async, auto OpenAPI docs. |
| Embeddings | `all-MiniLM-L6-v2` (384-dim) via `sentence-transformers` | Fixed by PRD. Small, fast, CPU-friendly. |
| Vector DB | ChromaDB (persistent local client) | Fixed by PRD. Zero-ops for a demo, metadata filtering built in. |
| LLM | Groq API — `qwen/qwen3.8-27b` | Fixed by PRD. Low latency inference. |
| HTTP client (loader) | `httpx` + `selectolax`/`BeautifulSoup` | Controlled fetch of exactly 5 URLs, no crawler. |
| Config | `pydantic-settings` + `.env` | Typed config, secrets never in code. |
| Testing | `pytest` + golden Q&A set | Verifies PRD success metrics. |

### Explicitly rejected

| Option | Why not |
|---|---|
| LangChain / LlamaIndex orchestration | Hides the pipeline stages the PRD requires to be *explicit*. We implement stages as plain, readable modules. |
| Web crawler (Scrapy, recursive fetch) | PRD forbids following internal links. Loader takes a hardcoded allowlist. |
| Cross-encoder reranker (v1) | Adds latency/deps; cosine top-k is sufficient for 5 pages. Listed as a future enhancement. |
| Server-side chat persistence | Out of scope (PRD §12). Conversation lives in browser memory. |

---

## 3. Repository Layout

```
rag-buildhour/
├── backend/
│   ├── app/
│   │   ├── main.py                  # FastAPI app factory, CORS, routers
│   │   ├── api/
│   │   │   ├── chat.py              # POST /api/chat
│   │   │   └── meta.py              # GET /api/health, /api/meta, /api/schemes
│   │   ├── core/
│   │   │   ├── config.py            # Settings (env)
│   │   │   ├── logging.py           # Structured logs, no-PII formatter
│   │   │   └── ratelimit.py         # P9 sliding-window limiter + middleware
│   │   ├── models/
│   │   │   └── schemas.py           # Pydantic request/response models
│   │   ├── rag/
│   │   │   ├── corpus.py            # THE allowlist: 5 URLs + scheme metadata
│   │   │   ├── loader.py            # Stage 1 — Loading
│   │   │   ├── chunker.py           # Stage 2 — Chunking
│   │   │   ├── embedder.py          # Stage 3 — Embedding
│   │   │   ├── vectorstore.py       # Chroma client/collection wrapper
│   │   │   ├── retriever.py         # Stage 4 — Retrieval
│   │   │   ├── prompts.py           # System + user prompts, refusal templates
│   │   │   ├── generator.py         # Stage 5 — Generation (Groq)
│   │   │   ├── validator.py         # Citation, length, advice, number grounding
│   │   │   └── guardrails.py        # PII + intent pre-classifier
│   │   └── services/
│   │       └── chat_service.py      # Orchestrates one chat turn
│   ├── scripts/
│   │   └── ingest.py                # CLI: python -m scripts.ingest [--rebuild]
│   ├── data/
│   │   ├── raw/                     # Loaded page text (JSON per URL)
│   │   ├── manifest.json            # url, scheme, fetched_at, content_hash
│   │   └── chroma/                  # Chroma persistence dir
│   ├── eval/
│   │   ├── retrieval_golden.jsonl   # 15 factual queries
│   │   ├── retrieval_probe.py       # Stage 4 hit@3 + DoD checks
│   │   ├── generation_probe.py      # Stage 5 contract + latency
│   │   ├── guardrail_probe.py       # P6 PII/advice/performance checks
│   │   ├── golden_set.jsonl         # P8 30-case end-to-end set
│   │   └── run_eval.py              # P8 PRD §10 metrics
│   ├── tests/
│   ├── requirements.txt
│   ├── Dockerfile                   # P9 backend image (model baked in, /data)
│   ├── Dockerfile.vercel            # P9 Vercel container (corpus baked, /tmp)
│   ├── docker-entrypoint.sh         # P9 first-boot ingest + serve
│   ├── vercel-start.sh              # P9 stage baked corpus/model into /tmp
│   └── .env.example
├── frontend/
│   ├── src/
│   │   ├── app/page.tsx             # Chat page
│   │   ├── components/
│   │   │   ├── ChatWindow.tsx
│   │   │   ├── MessageBubble.tsx
│   │   │   ├── CitationLink.tsx
│   │   │   ├── Composer.tsx
│   │   │   ├── EmptyState.tsx       # Welcome + 3 example questions
│   │   │   ├── DisclaimerBar.tsx
│   │   │   └── TypingIndicator.tsx
│   │   ├── lib/api.ts               # Typed fetch wrapper + ApiError
│   │   └── types.ts
│   ├── Dockerfile                   # P9 multi-stage Next.js image
│   └── package.json
├── docker-compose.yml               # P9 backend + frontend + mf_data volume
├── render.yaml                      # P9 Render blueprint for the API
└── docs/
    ├── PRD.md
    ├── architecture.md
    ├── Implementation.md
    ├── demo.md
    ├── deployment.md              # P9 runbook + verification
    ├── screenshots/              # captured from the production build
    └── problem statement.txt
```

---

## 4. Stage 1 — Loading

**Module:** `rag/loader.py` · **Run:** offline, `python -m scripts.ingest`

### Corpus allowlist (`rag/corpus.py`)

Single source of truth. Any URL not in this table is rejected downstream.

| scheme_id | scheme_name | aliases (for query matching) | URL |
|---|---|---|---|
| `amc` | HDFC Mutual Fund (AMC overview) | hdfc mutual fund, hdfc amc, fund house, amc | `https://groww.in/mutual-funds/amc/hdfc-mutual-funds` |
| `large_cap` | HDFC Large Cap Fund - Direct Growth | hdfc large cap, large cap fund, large cap | `.../hdfc-large-cap-fund-direct-growth` |
| `flexi_cap` | HDFC Flexi Cap Fund - Direct Plan Growth | hdfc flexi cap, flexi cap fund, flexi cap, hdfc equity fund¹ | `.../hdfc-equity-fund-direct-growth` |
| `elss` | HDFC ELSS Tax Saver - Direct Plan Growth | hdfc elss, elss tax saver, elss, tax saver, tax saving fund | `.../hdfc-elss-tax-saver-fund-direct-plan-growth` |
| `mid_cap` | HDFC Mid Cap Fund - Direct Growth | hdfc mid cap, mid cap fund, mid cap, midcap | `.../hdfc-mid-cap-fund-direct-growth` |

¹ **Important:** the Flexi Cap page slug is `hdfc-equity-fund-direct-growth` (the scheme's former name). Query→scheme resolution must map "HDFC Equity Fund" to `flexi_cap`. Large Cap must not accidentally alias to "large and mid cap"; that alias was deliberately **not** added, because the five-page allowlist has no "Large and Mid Cap" scheme.

### Behaviour

1. Iterate the allowlist **only**. No `<a href>` extraction, no sitemap, no recursion.
2. `httpx.get(url, timeout=20, follow_redirects=True)` with a descriptive User-Agent.
3. Extract main content: strip nav/footer/ads/scripts; prefer `<main>`/article containers; normalise whitespace.
4. Preserve **section headings** in the extracted text (they drive section-aware chunking).
5. Write `data/raw/{scheme_id}.json`:
   ```json
   {
     "scheme_id": "flexi_cap",
     "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
     "page_title": "...",
     "fetched_at": "2026-12-01T10:22:31+05:30",
     "content_hash": "sha256:...",
     "sections": [{ "heading": "Expense ratio", "text": "..." }]
   }
   ```
6. Update `data/manifest.json` with `fetched_at` per URL — this drives **"Last updated from sources: <date>"**.

### Re-run semantics

`--rebuild` wipes the Chroma collection and re-embeds everything. Without the flag, pages whose `content_hash` is unchanged are skipped (idempotent refresh).

---

## 5. Stage 2 — Chunking

**Module:** `rag/chunker.py` · **Strategy:** section-aware + recursive character fallback

### Why section-aware

Groww scheme pages are structurally regular (Expense ratio, Exit load, Minimum SIP, Riskometer, Benchmark, Fund details). Keeping a fact inside its labelled section dramatically improves retrieval precision and lets us attach a human-readable section label to citations.

### Algorithm

```
for each section in raw.sections:
    if len(section.text) <= 900 chars:
        emit one chunk
    else:
        recursive split on ["\n\n", "\n", ". ", " "]
        chunk_size = 700 chars, overlap = 120 chars
        drop chunks < 120 chars (merge into neighbour)
```

| Parameter | Value | Note |
|---|---|---|
| `CHUNK_SIZE` | 700 chars | Fits ~1–2 facts + context; small enough for precise cosine match. |
| `CHUNK_OVERLAP` | 120 chars | Prevents facts split across boundaries. |
| `MIN_CHUNK` | 120 chars | Discards boilerplate fragments. |
| Splitter | Recursive character | No tokenizer dependency; deterministic. |

### Chunk record

```json
{
  "id": "flexi_cap::expense-ratio::0",
  "text": "Expense ratio ... 0.62% ...",
  "metadata": {
    "scheme_id": "flexi_cap",
    "scheme_name": "HDFC Flexi Cap Fund – Direct Plan Growth",
    "section": "Expense ratio",
    "source_url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
    "page_title": "...",
    "fetched_at": "2026-12-01T10:22:31+05:30",
    "chunk_index": 0
  }
}
```

Chunking parameters live in `config.py` and are recorded in `data/manifest.json` so the strategy is **documented and reproducible**, as the PRD requires.

---

## 6. Stage 3 — Embedding

**Module:** `rag/embedder.py`

- Model: `all-MiniLM-L6-v2` (`sentence-transformers`), 384 dimensions, CPU.
- Model is loaded **once** at process start and reused (singleton).
- Embeddings are **L2-normalised**; the Chroma collection uses cosine space (`hnsw:space="cosine"`).
- Embed the chunk text only (headings are already embedded in the text via section prefixes — see below).
- **Section prefix trick:** prepend `"{scheme_name} — {section}. "` to the text before embedding (but store the clean text). This disambiguates near-identical sentences across the 5 schemes (e.g., "Exit load: Nil" appears on several pages).

**Chroma collection:** `mf_faq_chunks`

| Setting | Value |
|---|---|
| Distance | cosine |
| Metadata filter keys | `scheme_id`, `section` |
| Persistence | `data/chroma/` (local persistent client) |

Ingestion writes in batches of 100 via `collection.upsert()` with deterministic IDs, so re-runs are idempotent.

---

## 7. Stage 4 — Retrieval

**Module:** `rag/retriever.py`

```
query
  │
  ├─▶ scheme resolver: fuzzy match query against corpus aliases
  │      ├─ match  → metadata filter {"scheme_id": <id>}
  │      └─ none   → named fund outside the five pages?
  │                   └─ yes → NO_CONTEXT (never borrow a neighbour's fact)
  │
  ├─▶ embed query (same model, normalised)
  │
  ├─▶ Chroma query(top_k=6, include=["documents","metadatas","distances"])
  │
  ├─▶ relevance gate:
  │      best cosine distance > THRESHOLD (0.55)
  │         → return NO_CONTEXT (triggers "not in sources" path)
  │
  └─▶ section gate:
         a section keyword was detected but no candidate chunk carries
         that fact type (e.g. statement)
            → return NO_CONTEXT
```

| Parameter | Value |
|---|---|
| `TOP_K` | 6 |
| `SIMILARITY_THRESHOLD` | 0.55 cosine distance (~0.45 similarity) — tune during eval |
| Max chunks sent to LLM | 6 (≈ 4.2k chars, well inside context) |

**Scheme resolution:** normalise the query (lowercase, strip punctuation), then match against aliases with `rapidfuzz` (token-set ratio ≥ 80). If two schemes match, prefer the longer alias match; if still ambiguous, keep all matches as filters and let generation state the scheme it answers for. No match → cross-scheme retrieval. Once a scheme resolves, the query is embedded as `"<query> <scheme_name>"` to mirror the `scheme_name — section.` document prefix (this is what keeps short queries like `ELSS lock-in?` inside the distance gate).

**Off-corpus guard:** when no scheme resolves, `mentions_uncovered_scheme()` looks for another fund house, an `HDFC` question that is not AMC-level, or a named fund (`<name> Fund/ETF/Scheme`) and returns no context. This is necessary because "HDFC Small Cap Fund" is only 0.16 from Mid Cap's exit-load chunk — close enough to pass the distance gate and produce a confidently wrong answer.

**Section gate:** a detected core section that appears in no candidate chunk (measured against `section + text`) also returns no context. The corpus has no statement/capital-gains text, so those questions deterministically become `not_in_sources` instead of being answered from adjacent chunks.

**Section boost:** if the query contains a section keyword (`expense`, `exit load`, `sip`, `lock-in`, `riskometer`, `benchmark`, `statement`, `capital gain`), promote the best chunks whose `section + text` contains the keyword. Matching text rather than the `section` metadata is necessary because facts like expense ratio live under `Overview`. `top_k=3` worth of boosted chunks are merged with the primary results.

---

## 8. Stage 5 — Generation

**Module:** `rag/generator.py`, `rag/prompts.py`

### Call shape

- Groq Chat Completions, `temperature=0.1`, `max_tokens=350`, JSON mode.
- The LLM is **grounded**: it receives only the retrieved chunks plus the response contract. No open-domain knowledge.

### Output contract (JSON)

```json
{
  "intent": "factual | advice | performance | out_of_scope | not_in_sources",
  "answer": "≤3 sentences, plain text, no markdown links",
  "citation_url": "https://groww.in/... (must be one of the 5 allowlisted URLs)",
  "citation_label": "HDFC Flexi Cap Fund — Expense ratio",
  "answered_from_sources": true
}
```

### System prompt (essentials)

```
You are a facts-only mutual fund FAQ assistant for Groww pages about HDFC Mutual Fund.

RULES
1. Answer ONLY using the CONTEXT below. Never use outside knowledge.
2. Answer in at most 3 sentences. No bullet lists. No markdown.
3. If CONTEXT does not contain the answer, set intent="not_in_sources",
   answered_from_sources=false, and say the information is not available on the
   provided page. Do not guess.
4. Never give investment advice, recommendations, or opinions about buying,
   selling, or holding. Never compute or compare returns.
   If asked, set intent="advice" or "performance" and return a polite refusal.
5. Do not mention PII or ask for it.
6. Return JSON only, matching the schema.

CONTEXT
[1] (HDFC Flexi Cap Fund — Expense ratio) ...
[2] (HDFC Flexi Cap Fund — Exit load) ...
```

### Refusal templates (deterministic, not left to the model)

| Intent | Response |
|---|---|
| `advice` | "I can only share facts from official HDFC Mutual Fund pages, not investment advice. The linked scheme page has the details." |
| `performance` | "I don't compute or compare returns. The linked scheme page has the official performance figures." |
| `not_in_sources` | "That detail isn't available on the official pages I cover." |
| `pii_detected` | "Please don't share personal or account information. I only answer general scheme questions." |

The link is carried in the response's `citation` field, not in the answer text. For performance questions it points at the scheme page (or AMC page) because the official factsheet is outside the 5-URL allowlist. Using fixed templates for refusals guarantees FR-6/FR-7 compliance even if the model drifts.

---

## 9. Guardrails & Response Validator

**Module:** `rag/guardrails.py`

### Pre-retrieval

| Check | Rule | Action |
|---|---|---|
| PII | Regex for PAN (`[A-Z]{5}[0-9]{4}[A-Z]`), Aadhaar (12 digits, Verhoeff-optional), 10-digit phone, email, OTP-like `\b\d{4,6}\b` near "otp", 9–18 digit account numbers | Block, return PII template, **do not log the raw text** |
| Empty/long input | > 500 chars or empty | Reject with validation message |
| Prompt injection | "ignore previous instructions", "system prompt", "act as" | Treat as `out_of_scope`; never echo system prompt |

### Post-generation

| Check | Failure handling |
|---|---|
| `citation_url` ∈ allowlist | Strip any other URL; fall back to top retrieved chunk's URL |
| Exactly one citation | Remove additional URLs from answer text |
| Sentence count ≤ 3 | Truncate at sentence 3 |
| `answered_from_sources=false` | Force `not_in_sources` template |
| PII detected in the answer | Fixed PII refusal, no link |
| Model declares advice/performance/out_of_scope | Replace its wording with the fixed template |
| Advice language detected (should/shouldn't/recommend/guaranteed) | Replace with refusal template |
| Numbers in answer not present in retrieved context | Normalise commas/zeros/`%`, then `not_in_sources` on mismatch (no retry) |

### Response assembly (server-side, always)

```
{answer}
Last updated from sources: {manifest.fetched_at formatted as "01 Dec 2026"}
Source: {citation_url}
```

The "Last updated" line and the citation are **appended by the server**, not generated by the LLM — guaranteeing FR-2/FR-4 100% of the time.

---

## 10. API Design

Base: `/api`

### `POST /api/chat`

```json
// request
{ "message": "What is the exit load for HDFC Flexi Cap Fund?", "history": [] }
```

```json
// 200 response
{
  "intent": "factual",
  "answer": "The exit load for HDFC Flexi Cap Fund is ...",
  "citation": { "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
                "label": "HDFC Flexi Cap Fund — Exit load" },
  "last_updated": "01 Dec 2026",
  "answered_from_sources": true,
  "request_id": "req_8f2c"
}
```

| Status | Meaning |
|---|---|
| 200 | Answer, refusal, or `not_in_sources` (all are valid product responses) |
| 422 | Empty/oversized input |
| 429 | Rate limited (10 req/min per IP) |
| 503 | Groq/Chroma unavailable → friendly retry message |

**Streaming:** v1 is non-streaming; the frontend shows a typing indicator (FR-13). SSE streaming (`text/event-stream` with a final `citation` event) is a post-v1 enhancement — the response contract already supports it.

### Other endpoints

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness + Chroma collection count + model loaded |
| GET | `/api/meta` | `last_updated`, corpus manifest summary |
| GET | `/api/schemes` | 5 schemes (id, name, url) — powers example chips |

### Session handling

No server-side sessions (out of scope). The client sends the last N=4 turns as `history` for pronoun resolution ("its expense ratio"); the server trims and never persists it.

---

## 11. Frontend Architecture

```
page.tsx
 └── ChatWindow (owns messages[] state, scroll anchor)
      ├── EmptyState            (welcome + 3 example question chips)
      ├── MessageBubble[]       (user / assistant)
      │     └── CitationLink    (icon + label + ↗, target=_blank, rel=noopener)
      ├── TypingIndicator       (shown while awaiting /api/chat)
      ├── DisclaimerBar         (persistent: "Facts-only. No investment advice.")
      └── Composer              (textarea, Enter to send, Shift+Enter newline, disabled while loading)
```

| Concern | Decision |
|---|---|
| State | Local React state only (`useState`/`useReducer`); no persistence, no analytics on message content. |
| Layout | Single centred column (max-w-3xl), composer fixed to bottom with safe-area padding, messages scroll above — Claude/ChatGPT pattern. |
| Design | Groww-aligned palette (green accent `#00B386`-family), Inter font, 8px radius, soft borders; light theme v1, dark-mode-ready tokens. |
| Citation | Rendered as a distinct pill/card below the answer text, not inline markdown. |
| Errors | Inline system bubble: "Couldn't reach the assistant. Try again." with retry. |
| Accessibility | Focus ring on composer, `aria-live="polite"` on the message list, ≥4.5:1 contrast, keyboard-only usable. |
| Disclaimer | Sticky bar directly above the composer so it is always visible (FR-9). |
| Env | `NEXT_PUBLIC_API_BASE_URL` only; **no secrets in the browser**. |

### Example questions (chips)

1. "What is the expense ratio of HDFC Flexi Cap Fund?"
2. "What is the lock-in period for HDFC ELSS Tax Saver?"
3. "How do I download my capital gains statement?"

---

## 12. Request Flow (end to end)

```
1. User submits message
2. Composer disables, TypingIndicator shown
3. POST /api/chat
4.   validate input length / shape            → 422 if invalid
5.   PII scan                                → template, stop
6.   prompt-injection scan                   → out_of_scope, stop
7.   intent pre-classifier (keywords)        → advice/performance may short-circuit
8.   scheme resolution                       → metadata filter
9.   embed query (MiniLM)
10.  Chroma top-6 (+ section boost)
11.  relevance / off-corpus / missing-section gates → NO_CONTEXT if weak
12.  build prompt with chunks
13.  Groq call (JSON mode, temp 0.1)
14.  parse + validate JSON
15.  post-checks (citation allowlist, ≤3 sentences, numbers grounded)
16.  validate; on failure use a deterministic refusal (transport/JSON errors retry twice)
17.  append "Last updated from sources" + source
18.  log request_id, stage latencies, chunk ids (no message text)
19.  return JSON
20. UI renders answer + CitationLink, re-enables composer
```

---

## 13. Configuration

`.env.example`

```ini
# LLM
GROQ_API_KEY=            # never committed
GROQ_MODEL=qwen/qwen3.8-27b
GROQ_TEMPERATURE=0.1
GROQ_MAX_TOKENS=350

# Embeddings
EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2

# Storage
RAW_DIR=./data/raw
MANIFEST_PATH=./data/manifest.json
CHROMA_PATH=./data/chroma
CHROMA_COLLECTION=mf_faq_chunks

# Retrieval
TOP_K=6
SECTION_BOOST_K=3
SIMILARITY_THRESHOLD=0.55

# Chunking
CHUNK_SIZE=700
CHUNK_OVERLAP=120
MIN_CHUNK=120

# API
CORS_ORIGINS=["http://localhost:3000"]
RATE_LIMIT_PER_MIN=10
LOG_LEVEL=INFO
```

---

## 14. Error Handling & Fallbacks

| Failure | Detection | User-visible behaviour |
|---|---|---|
| Groq timeout / 5xx | `httpx` timeout (20 s), retry ×2 exponential | "The assistant is temporarily unavailable. Please try again." |
| Groq rate limit | 429 from SDK | Same, plus server-side backoff |
| Model returns invalid JSON | `json.loads` fails | One repair retry → fallback template |
| Chroma empty / not ingested | collection count = 0 | "The knowledge base isn't ready yet." + `/api/health` reports `degraded` |
| No relevant chunks | distance gate | `not_in_sources` template + best-effort URL |
| Citation hallucinated | allowlist check | Replace with top chunk's `source_url` |
| Page fetch fails during ingest | non-200 / empty main content | Ingest fails loudly for that URL; manifest marks `failed`; stale copy retained |

---

## 15. Observability

- **Structured JSON logs** per request: `request_id`, `intent`, `scheme_filter`, `top_k_ids`, `top_distance`, `stage_latencies_ms`, `validation_flags`, `model`, `tokens_in/out`.
- **Never log**: user message text, chat history, or any PII match.
- `GET /api/health` exposes: `status`, `chunks`, `embedding_model_loaded`, `last_ingest_at`.
- Optional: a `/api/debug/retrieval` endpoint (disabled in prod) returning chunk previews for demo walkthroughs.

---

## 16. Evaluation Plan

`eval/golden_set.jsonl` — ~30 labelled cases across the 7 core question types × 5 schemes, plus refusals and out-of-corpus questions.

```json
{"id":"g01","query":"What is the expense ratio of HDFC Flexi Cap Fund?","expect_intent":"factual","expect_scheme":"flexi_cap","expect_contains":["0.74"]}
```

`python eval/run_eval.py --out eval/report.json` reports the PRD §10 metrics:

| Metric | Target | Computed as |
|---|---|---|
| Citation validity | 100% | citation ∈ allowlist and matches the expected scheme URL |
| ≤3 sentences | 100% | regex sentence split on the answer body |
| Factual accuracy | ≥ 90% | `expect_contains` / `expect_any` match on key facts |
| Refusal accuracy | 100% | intent label + exact fixed-template prefix |
| Unsupported → `not_in_sources` | 100% | intent + exact template, no borrowed fact |
| P50 latency | < 4 s | median of the 15 factual (LLM) cases |

The runner waits 1.2 s between cases by default (`--delay-ms`) to avoid turning a
free-tier rate limit into artificial latency. Retrieval is tuned first (top_k,
threshold, chunk size) with the retrieval-only hit rate, then generation.

---

## 17. Security & Privacy

| Concern | Control |
|---|---|
| PII in transit | Blocked at API boundary; never logged or stored; no DB of messages. |
| API key exposure | Groq key server-side only; frontend calls our API, never Groq. |
| Prompt injection | Pre-scan + system prompt + output validators; no tool access, so blast radius is limited to text. |
| Hallucinated URLs | Allowlist enforcement on every response. |
| Abuse | Per-IP rate limit, 500-char input cap. |
| CORS | Explicit origin allowlist. |
| Scraping ethics | 5 fixed public pages, descriptive UA, single fetch per ingest, no link-following. |

---

## 18. Deployment

**Local demo (primary)**

```
backend:  uvicorn app.main:app --reload --port 8000
frontend: npm run dev            # localhost:3000
ingest:   python -m scripts.ingest --rebuild   # run once before demo
```

**Containerised (implemented in Phase 9)**

```
docker compose up --build
├── backend    python:3.12-slim
│              ├── model baked in at build (/opt/hf-cache)
│              ├── entrypoint ingests on first boot if manifest/chroma is absent
│              ├── uvicorn on :8000, HEALTHCHECK /api/health
│              └── volume mf_data -> /data (raw, manifest, chroma)
└── frontend   node:22-alpine, npm run build && npm start on :3000
               NEXT_PUBLIC_API_BASE_URL is a build arg (inlined by Next.js)
```

`render.yaml` describes the same backend as a long-running Render Docker service
with a 2 GB disk at `/data`. The primary hosted path is **two Vercel projects**:
`frontend/` (Next.js) and `backend/` (container preset, `Dockerfile.vercel`),
which bakes the corpus into the image because a Vercel container has a read-only
filesystem and no persistent disk. `vercel-start.sh` copies the corpus and model
cache to `/tmp` at boot; `PORT=8000` is required. `CORS_ORIGINS` is a JSON array,
not a comma list.

**Rate limiting.** `app/core/ratelimit.py` implements a thread-safe sliding
window keyed by client IP (`X-Forwarded-For` aware) on `POST /api/chat` only.
`RATE_LIMIT_PER_MIN=10` by default; `0` disables it. Health probes are exempt so
platform checks never receive a 429. A 429 carries `Retry-After`; CORS exposes
that header so the browser can show the wait before the Retry button. State is
per process: multiple workers multiply the effective limit, which is acceptable
for a demo and documented.

Chroma runs embedded in the backend process (persistent `/data` volume on
Compose/Render, `/tmp` staging on Vercel) — no separate service needed at this
scale. The corpus is built once and reused; on Compose/Render set
`RUN_INGEST=always` to refresh it on every container start, and on Vercel bump
`CORPUS_REFRESH` and redeploy. Full instructions and verification commands:
[`deployment.md`](deployment.md).

> Docker is not installed on the build machine, so the images and Compose stack
> were reviewed but not container-built locally. Rate limiting, CORS, health
> checks, persistence, and secret hygiene were verified without Docker.

---

## 19. Build Phases (mapped to PRD)

| Phase | Deliverable | Done when |
|---|---|---|
| **P0 — Skeleton** | Repo layout, config, FastAPI + Next.js hello world | `/api/health` 200; UI renders |
| **P1 — Loading** | `corpus.py`, `loader.py`, raw JSON + manifest | 5/5 pages loaded, sections extracted |
| **P2 — Chunking** | `chunker.py`, chunk stats printed | ~40–120 chunks, no empty/oversized chunks |
| **P3 — Embedding** | `embedder.py`, `vectorstore.py`, `ingest.py` | Chroma count = chunk count; re-run idempotent |
| **P4 — Retrieval** | `retriever.py`, scheme resolver, relevance gate | Retrieval hit rate ≥ 90% on golden set |
| **P5 — Generation** | `generator.py`, prompts, validator | Factual answers ≤3 sentences with 1 citation |
| **P6 — Guardrails** | PII, intent, refusal templates | Advice/PII cases 100% handled |
| **P7 — UI** | Chat UI, citations, disclaimer, chips | All FR-8…FR-13 pass |
| **P8 — Eval & polish** | `run_eval.py`, latency tuning, README | PRD §11 acceptance criteria all checked |
| **P9 — Deploy (optional)** | Dockerfiles, Vercel container, Compose, Render blueprint, rate limiter | Compose/Render build + public URL (artifacts implemented; container build unverified here) |

---

## 20. Risks & Mitigations

| Risk | Impact | Mitigation |
|---|---|---|
| Groww page structure changes | Loader extracts noise or nothing | Section-heading heuristics + ingest fails loudly + content hash diff review |
| Flexi Cap URL slug mismatch (`hdfc-equity-fund`) | Wrong scheme answers | Explicit alias mapping; assert page title contains "Flexi Cap" at load time |
| Groq model ID unavailable | Pipeline can't generate | Verify in P0; keep model in env var so swap is one line |
| Facts spread across sections | Chunk misses a number | Overlap + section boost + top_k 6 |
| LLM leaks advice despite prompt | Compliance breach | Deterministic refusal templates + output verb scan |
| Duplicate facts across 5 pages | Wrong scheme cited | Section-prefixed embeddings + scheme metadata filter |
| "Last updated" ambiguity | Transparency gap | Use `manifest.fetched_at`; shown as fetch date, labelled "from sources" |

---

## 21. Future Enhancements (post-demo)

- SSE token streaming and copy/feedback buttons.
- Cross-encoder reranker for retrieval precision.
- Ingestion diffing + scheduled refresh with change alerts.
- Multi-AMC expansion behind a `scheme_id` namespace.
- Hindi language support.
- Automated nightly eval run in CI with regression gates.
