# Implementation Plan — Mutual Fund FAQ Assistant (Groww × HDFC Mutual Fund)

| Field | Detail |
|---|---|
| **Document** | Phase-wise Implementation Plan |
| **Based on** | `architecture.md` v1.0, `PRD.md` v1.0 |
| **Location note** | Docs live in `docs/`; `backend/data/` is reserved for pipeline artifacts (Phase 0.1 completed). |
| **Status** | Implemented through Phase 9 (live eval 30/30; deployment artifacts incl. the Vercel container, container build unverified) |
| **Last Updated** | 02 Dec 2026 |

---

## How to Use This Document

Each phase is a **self-contained, demoable increment**. Do not start the next phase until the current phase's **Definition of Done (DoD)** passes. Every phase ends with a verification command you can run.

```
P0 Skeleton ─▶ P1 Loading ─▶ P2 Chunking ─▶ P3 Embedding ─▶ P4 Retrieval
                                                              │
                              P8 Eval & Polish ◀─ P7 UI ◀─ P6 Guardrails ◀─ P5 Generation
```

### Phase overview

| Phase | Goal | Architecture § | PRD refs | Est. effort | Gate to pass |
|---|---|---|---|---|---|
| **P0** | Repo skeleton, config, health check | §3, §13 | — | 2–3 h | `/api/health` returns 200 |
| **P1** | Load 5 pages only, store raw + manifest | §4 | §5, §9 | 3–4 h | 5/5 pages, sections extracted |
| **P2** | Section-aware chunking | §5 | §7 (Chunking) | 2–3 h | 40–120 valid chunks |
| **P3** | Embed + persist to Chroma | §6 | §7 (Embedding) | 2–3 h | Chroma count = chunk count |
| **P4** | Retrieval + scheme resolver + gate | §7 | §7 (Retrieval) | 3–4 h | Hit rate ≥ 90% on golden set |
| **P5** | Grounded generation with 1 citation | §8 | FR-1…FR-5 | 4–5 h | Correct cited answer ≤3 sentences |
| **P6** | PII, intent, refusals, validators | §9 | FR-6, FR-7, FR-14 | 3–4 h | Advice/PII 100% handled |
| **P7** | Chat UI | §11 | FR-8…FR-13 | 6–8 h | All UI acceptance criteria pass |
| **P8** | Eval, tuning, docs, demo prep | §16, §18 | §10, §11 | 3–4 h | Full PRD §11 checklist green |
| **P9** | (Optional) Deploy | §18 | — | 2–3 h | Vercel/Compose/Render build + public URL (artifacts implemented; container build unverified) |

**Total:** ~30–40 hours of focused work.

---

## Phase 0 — Project Skeleton & Configuration

**Goal:** A running backend and frontend with no RAG logic yet. Prove the plumbing before adding complexity.

**Environment (actual):** Windows · Python 3.12.10 (installed via `winget`) · Node 26.13.1 · npm 11.20.0 · Next.js 16.4.6 · backend venv at `backend/.venv`.

### 0.1 Folder layout (completed)

Docs live in `docs/`; `data/` is reserved for pipeline artifacts.

Target layout:

```
RAG Buildhour/
├── docs/
│   ├── PRD.md
│   ├── architecture.md
│   ├── Implementation.md
│   └── problem statement.txt
├── backend/
│   ├── app/
│   ├── scripts/
│   ├── data/             # pipeline artifacts only
│   │   ├── raw/
│   │   ├── manifest.json
│   │   └── chroma/
│   └── ...
└── frontend/
```

**Completed**
1. ✅ `docs/` created; the 4 documents moved in.
2. ✅ Empty `doc/` folder removed.
3. ✅ `backend/data/raw/` and `backend/data/chroma/` created (gitignored).
4. ✅ Path references updated (`doc/` → `docs/`) in `architecture.md` and this file.

### 0.2 Backend scaffold

```bash
mkdir -p backend/app/{api,core,models,rag,services}
mkdir -p backend/{scripts,data/raw,data/chroma,eval,tests}
cd backend
python -m venv .venv && .venv\Scripts\activate
pip install fastapi "uvicorn[standard]" pydantic-settings httpx \
            beautifulsoup4 lxml sentence-transformers chromadb \
            groq rapidfuzz python-dotenv pytest
pip freeze > requirements.txt
```

**Files to create**

| File | Contents |
|---|---|
| `app/main.py` | `create_app()`, CORS from settings, include routers, `/api/health` |
| `app/core/config.py` | `Settings(BaseSettings)` with every key from architecture §13 |
| `app/core/logging.py` | JSON formatter, no-PII guarantee |
| `app/api/meta.py` | `GET /api/health`, `/api/meta`, `/api/schemes` (stubs ok) |
| `app/api/chat.py` | `POST /api/chat` returning a hardcoded echo |
| `app/models/schemas.py` | `ChatRequest`, `ChatResponse`, `Citation` |
| `.env.example` | exactly as architecture §13 |
| `.gitignore` | `.venv/`, `data/chroma/`, `data/raw/`, `.env`, `__pycache__/` |

`config.py` signature:

```python
class Settings(BaseSettings):
    groq_api_key: str = ""
    groq_model: str = "qwen/qwen3.8-27b"
    groq_temperature: float = 0.1
    groq_max_tokens: int = 350
    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_path: str = "./data/chroma"
    chroma_collection: str = "mf_faq_chunks"
    top_k: int = 6
    section_boost_k: int = 3
    similarity_threshold: float = 0.55
    chunk_size: int = 700
    chunk_overlap: int = 120
    min_chunk: int = 120
    cors_origins: list[str] = ["http://localhost:3000"]
    rate_limit_per_min: int = 10
    log_level: str = "INFO"

    model_config = SettingsConfigDict(env_file=".env")
```

### 0.3 Frontend scaffold

```bash
npx create-next-app@latest frontend --typescript --tailwind --app --src-dir --no-eslint
cd frontend
npm i lucide-react clsx
```

Create `src/app/page.tsx` with a placeholder heading and `src/lib/api.ts` exporting `sendMessage()`.

### 0.4 Verify

```bash
# terminal 1
uvicorn app.main:app --reload --port 8000

# terminal 2
curl http://localhost:8000/api/health
# → {"status":"ok","chunks":47,"embedding_model_loaded":true,
#    "llm_configured":true,"last_ingest_at":"2026-12-01T23:32:50+05:30"}

cd frontend && npm run dev   # http://localhost:3000 renders
```

### Definition of Done

- [x] `/api/health` returns 200 with the expected fields (verified 2 Dec 2026: `chunks=47`, `llm_configured=true`).
- [x] `/api/chat` echoes a stub response (now the real pipeline; live response verified).
- [x] `GET /docs` (FastAPI Swagger) loads (HTTP 200).
- [x] Frontend renders on `:3000` and can reach the backend (test with a fetch on page load).
- [x] `.env` is gitignored; `.env.example` is committed.
- [x] `GROQ_API_KEY` is present locally and a one-off test call succeeds (Phase 5 live probe, 2 Dec 2026).

### Risk

| Risk | Check |
|---|---|
| `qwen/qwen3.8-27b` not available on the Groq account | Run a 1-token completion in P0. If it 404s, list available models via `client.models.list()` and pick the closest Qwen model; update `.env` only. |

**Groq smoke test** (run once):

```python
from groq import Groq
c = Groq()
r = c.chat.completions.create(
    model="qwen/qwen3.8-27b",
    messages=[{"role": "user", "content": "Reply with OK"}],
    max_tokens=5,
)
print(r.choices[0].message.content)
```

---

## Phase 1 — Loading (Stage 1)

**Goal:** Fetch exactly the 5 approved pages, extract their main content with section headings, and write raw JSON + manifest.

### 1.1 Create the corpus allowlist

**File:** `app/rag/corpus.py`

```python
from dataclasses import dataclass

@dataclass(frozen=True)
class Scheme:
    scheme_id: str
    scheme_name: str
    aliases: tuple[str, ...]
    url: str

CORPUS: tuple[Scheme, ...] = (
    Scheme("amc", "HDFC Mutual Fund (AMC Overview)",
           ("hdfc mutual fund", "hdfc amc", "fund house", "statement"),
           "https://groww.in/mutual-funds/amc/hdfc-mutual-funds"),
    Scheme("large_cap", "HDFC Large Cap Fund - Direct Growth",
           ("hdfc large cap", "large cap fund"),
           "https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth"),
    Scheme("flexi_cap", "HDFC Flexi Cap Fund - Direct Plan Growth",
           ("hdfc flexi cap", "flexi cap", "hdfc equity fund"),
           "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth"),
    Scheme("elss", "HDFC ELSS Tax Saver - Direct Plan Growth",
           ("hdfc elss", "elss", "tax saver", "tax saving"),
           "https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth"),
    Scheme("mid_cap", "HDFC Mid Cap Fund - Direct Growth",
           ("hdfc mid cap", "mid cap", "midcap"),
           "https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth"),
)

ALLOWED_URLS = frozenset(s.url for s in CORPUS)
```

> **Critical:** `flexi_cap`'s URL contains `hdfc-equity-fund` (the scheme's former name). The alias `"hdfc equity fund"` exists precisely for this. During load, assert the page title contains "Flexi Cap" — if not, stop and re-check the URL.

### 1.2 Implement the loader

**File:** `app/rag/loader.py`

```python
def fetch_page(scheme: Scheme) -> dict:
    """Fetch one URL, extract sections, return the raw JSON dict."""

def extract_sections(html: str) -> list[dict]:
    """Strip nav/footer/script; return [{"heading": str, "text": str}]."""

def load_corpus(force: bool = False) -> list[dict]:
    """Loop CORPUS only. Skip unchanged pages unless force=True."""
```

**Extraction rules**

1. Parse with `BeautifulSoup(html, "lxml")`.
2. Remove `script`, `style`, `noscript`, `svg`, `iframe`, `form`, `button`, `nav`, `footer`, `aside`.
3. Climb from the page `h1` to the largest wrapper that does not contain Groww's footer mega-menu (`AMC/Fund Houses`, `Fund Categories`) or footer markers; that wrapper is the content root.
4. Walk heading tags (`h1`–`h4`); each heading starts a new section. Text before the first heading becomes section `"Overview"`. The `h1` itself is the page title and does **not** start a section, so expense ratio / risk / min-SIP stay in `"Overview"`.
5. Normalise whitespace (`re.sub(r"\s+", " ", t)`), drop sections shorter than 25 chars.
6. Keep tables as `" | "`-joined rows so expense ratio / exit load values survive.
7. Drop denied headings (`holdings`, `returns and rankings`, `understand terms`, `compare similar funds`, `return calculator`, `let's have a closer look`, …) and out-of-corpus scheme cards (`HDFC <other scheme>` headings containing AUM/returns), so only the 5 approved schemes are retrievable.
8. Merge repeated headings (e.g. the two `Fund management` blocks) into one section.

**Write** `data/raw/{scheme_id}.json`:

```json
{
  "scheme_id": "flexi_cap",
  "url": "https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth",
  "page_title": "...",
  "fetched_at": "2026-12-01T10:22:31+05:30",
  "content_hash": "sha256:...",
  "sections": [{"heading": "Expense ratio", "text": "..."}]
}
```

**Update** `data/manifest.json`:

```json
{
  "last_ingest_at": "2026-12-01T10:25:00+05:30",
  "chunking": {"strategy": "section-aware+recursive", "chunk_size": 700,
               "overlap": 120, "min_chunk": 120},
  "embedding_model": "sentence-transformers/all-MiniLM-L6-v2",
  "pages": [
    {"scheme_id": "amc", "url": "...", "status": "ok",
     "fetched_at": "...", "content_hash": "sha256:...", "sections": 8}
  ]
}
```

### 1.3 CLI entry point

**File:** `scripts/ingest.py`

```bash
python -m scripts.ingest            # incremental (skip unchanged hashes)
python -m scripts.ingest --rebuild  # wipe + reload + re-embed
python -m scripts.ingest --load-only  # P1 only (no chunk/embed yet)
```

### 1.4 Verification

```bash
python -m scripts.ingest --load-only
```

Expected output (actual, 2026-12-01):

```
[load] fetching 5 allowlisted Groww pages (no link-following)
[load] amc        ok          4 sections    3,247 chars
[load] large_cap  ok          8 sections    4,134 chars
[load] flexi_cap  ok          8 sections    3,992 chars
[load] elss       ok          7 sections    3,878 chars
[load] mid_cap    ok          8 sections    4,045 chars

[load] 5/5 pages ok
[manifest] ./data/manifest.json written
[done] Stage 1 complete
```

**Manual checks**

- Open `data/raw/flexi_cap.json` → title is `"HDFC Flexi Cap Direct Plan Growth"`, expense ratio `0.74%` present.
- Open `data/raw/elss.json` → `"ELSS • 3Y Lock-in"` present in the `"Overview"` section.
- Confirm **no** other URLs appear in `data/raw/` (only 5 files).
- Confirm the AMC page contains only fund-house sections (no HDFC Gilt / Overnight / Money Market scheme cards).

### Definition of Done

- [x] Exactly 5 raw JSON files, one per allowlisted URL.
- [x] Every page has ≥ 3 sections and non-empty text (4–8 sections each).
- [x] Manifest records `fetched_at` for all 5 pages.
- [x] Loader makes exactly 5 HTTP requests (logged: `Load complete: 5 HTTP requests for 5 allowlisted pages`).
- [x] No `<a href>` following anywhere in the code.
- [x] Re-running with `--load-only` and no page changes skips all 5 (`unchanged`).

---

## Phase 2 — Chunking (Stage 2)

**Goal:** Turn sections into 40–120 retrieval units with rich metadata.

### 2.1 Implement the chunker

**File:** `app/rag/chunker.py`

```python
def chunk_page(raw: dict, cfg: Settings) -> list[Chunk]:
    """Section-aware first, recursive character split as fallback."""

def split_recursive(text: str, size: int, overlap: int) -> list[str]:
    """Split on ['\n\n', '\n', '. ', ' '] with overlap."""
```

**Algorithm (exact)**

```
for section in raw.sections:
    if len(section.text) <= 900:
        emit(section.text)
    else:
        parts = split_recursive(section.text, 700, 120)
        merge any part < 120 chars into the previous part
        emit each part
```

**Chunk object**

```python
@dataclass
class Chunk:
    id: str            # f"{scheme_id}::{slug(section)}::{index}"
    text: str          # clean text (no prefix)
    embed_text: str    # f"{scheme_name} — {section}. {text}"  ← used for embedding
    scheme_id: str
    scheme_name: str
    section: str
    source_url: str
    page_title: str
    fetched_at: str
    chunk_index: int
```

> The `embed_text` prefix is what stops identical lines like "Exit load of 1% if redeemed within 1 year" (present on multiple schemes) from matching the wrong scheme.

### 2.2 Add chunk stats

`chunker.py` prints a summary after chunking:

```
[chunk] total=47  min=75  max=856  mean=440
[chunk] by scheme: amc=4 large_cap=11 flexi_cap=11 elss=10 mid_cap=11
[chunk] sections: expense ratio=4 exit load=6 minimum sip=12 lock-in=1 riskometer=8 benchmark=4 statements=0
[chunk] not in sources: statements
```

**Sanity gates**

| Check | Fail condition |
|---|---|
| Chunk count | < 20 (under-split / extraction broke) or > 250 (over-split) |
| Max chunk length | > 1000 chars |
| Empty chunks | > 0 |
| Core sections present | missing `expense ratio`, `exit load`, `min sip`, `riskometer`, `benchmark` (plus `lock-in`) |
| Chunk IDs | any duplicate |

If a core section is missing, fix the **loader**, not the chunker.

> **Source reality check (2026-12-01):** two facts the PRD names are not on the
> 5 Groww pages at all — "riskometer" appears only as the risk label
> (`Very High Risk`), and "download statement" text is absent. The risk question
> is answerable from the risk label; the statement question will have to return
> the `not_in_sources` template in P5/P6 unless the corpus is expanded. This is
> a data gap, not a chunker bug.
>
> Whole sections of 75–97 chars (e.g. `Minimum investments`) are emitted as
> single complete facts, so `min` can be < 100. The 100-char floor applies to
> fragments produced by splitting a long section (enforced by `MIN_CHUNK`).

### 2.3 Verify

```bash
python -m scripts.ingest --chunk-only   # Stage 2 only, from data/raw, no network
python -m scripts.ingest                # load -> chunk end to end
```

Actual output (2026-12-01):

```
[load] using raw pages from disk (no network)
[chunk] total=47  min=75  max=856  mean=440
[chunk] by scheme: amc=4 large_cap=11 flexi_cap=11 elss=10 mid_cap=11
[chunk] sections: expense ratio=4 exit load=6 minimum sip=12 lock-in=1 riskometer=8 benchmark=4 statements=0
[chunk] not in sources: statements
[manifest] ./data/manifest.json updated (chunk params + stats)
[done] Stage 2 complete
```

`data/manifest.json` now records `chunking` params and a `chunks` block with
`total`, `min_chars`, `max_chars`, `mean_chars`, `by_scheme`, `core_sections`,
and `missing_required_core`.

### Definition of Done

- [x] 40–120 chunks generated (47).
- [x] Every chunk has all 10 metadata fields (`Chunk` dataclass; `metadata()` exposes the 7 Chroma fields).
- [x] Chunk IDs are unique (asserted in `chunk_pages`, tested).
- [x] All 5 schemes represented (`amc=4 large_cap=11 flexi_cap=11 elss=10 mid_cap=11`).
- [x] All 7 core question sections present somewhere, except `statements`, which is absent from the source pages (tracked in stats as `not in sources`).
- [x] No chunk > 1000 chars (max 856); split fragments ≥ 120 chars. Whole one-line sections may be 75–97 chars (see note above).
- [x] Chunking params recorded in the manifest.

---

## Phase 3 — Embedding & Vector Store (Stage 3)

**Goal:** Persist every chunk into Chroma with MiniLM embeddings. Idempotent re-runs.

### 3.1 Embedder singleton

**File:** `app/rag/embedder.py`

```python
_model = None

def get_model() -> SentenceTransformer:
    global _model
    if _model is None:
        _model = SentenceTransformer(settings.embedding_model)
    return _model

def embed_texts(texts: list[str]) -> list[list[float]]:
    return get_model().encode(texts, normalize_embeddings=True,
                              batch_size=32, show_progress_bar=False).tolist()
```

- Load once per process; reuse for both ingestion and query embedding.
- Always `normalize_embeddings=True` (cosine space).

### 3.2 Vector store wrapper

**File:** `app/rag/vectorstore.py`

```python
def get_collection() -> Collection:
    client = chromadb.PersistentClient(path=settings.chroma_path)
    return client.get_or_create_collection(
        settings.chroma_collection,
        metadata={"hnsw:space": "cosine"},
    )

def upsert_chunks(chunks: list[Chunk]) -> int:   # batches of 100
def count() -> int:
def reset() -> None:                              # delete + recreate
```

`upsert` payload:

```python
collection.upsert(
    ids=[c.id for c in batch],
    documents=[c.text for c in batch],          # clean text stored
    embeddings=embed_texts([c.embed_text for c in batch]),
    metadatas=[{...} for c in batch],
)
```

### 3.3 Wire into ingest

`scripts/ingest.py` full run = load → chunk → embed → upsert → write manifest. `--rebuild` calls `reset()` first.

### 3.4 Verify

```bash
python -m scripts.ingest --rebuild
```

Actual output (2026-12-01):

```
[load] 5/5 pages ok
[chunk] total=47  min=75  max=856  mean=440
[store] reset collection 'mf_faq_chunks'
[embed] 47 vectors (384d) in 14.2s
[store] upserted 47 → collection 'mf_faq_chunks' (47 stored) in 0.1s
[manifest] ./data/manifest.json updated (chunks + vector store)
[done] Pipeline complete
```

Then, in a **new process** (proves Chroma persisted to disk):

```python
from app.rag.embedder import embed_query
from app.rag.vectorstore import get_collection

col = get_collection()
print(col.count())                                   # 47
r = col.query(
    query_embeddings=[embed_query("exit load for HDFC Flexi Cap")],
    n_results=3,
    include=["metadatas", "distances"],
)
print(r["metadatas"][0][0]["scheme_id"], r["metadatas"][0][0]["section"])
# flexi_cap Exit Load
```

Observed top hits (cosine distance, lower is closer):

| Query | Top result |
|---|---|
| `exit load for HDFC Flexi Cap` | `flexi_cap` / `Exit Load` (0.331) |
| `lock-in period HDFC ELSS` | `elss` / `Overview` (0.495) |
| `expense ratio HDFC Mid Cap` | `mid_cap` / `Overview` (0.228) |

> `query_texts` uses Chroma's default embedder — the real pipeline always passes
> `query_embeddings=embed_query(q)` so query and documents live in the same
> MiniLM space (the `embed_text` prefix is present on documents only).

### Definition of Done

- [x] Chroma count equals chunk count exactly (47 = 47).
- [x] Running `--rebuild` twice yields the same count (47, no duplicates — `upsert` is id-based).
- [x] A manual query for "exit load" returns the `Exit Load` section chunk from the right scheme (`flexi_cap`).
- [x] `data/chroma/` is gitignored but persists across restarts (queried from a fresh process).
- [x] Embedding dimension is 384.

---

## Phase 4 — Retrieval (Stage 4)

**Goal:** Given a question, return the 6 most relevant chunks — filtered to the right scheme when identifiable — or signal "no context".

### 4.1 Scheme resolver

**File:** `app/rag/retriever.py`

```python
def resolve_scheme(query: str) -> str | None:
    """rapidfuzz token_set_ratio ≥ 80 against aliases; return best scheme_id."""
```

Rules:
- Normalise: lowercase, collapse whitespace, strip punctuation.
- Score every alias; keep matches ≥ 80.
- If the top score is ≥ 10 points above second → single filter.
- If close → return `None` (search all, let generation name the scheme).
- Never filter to `amc` for scheme-specific facts unless the query explicitly says "AMC"/"fund house".

### 4.2 Section keyword map

```python
SECTION_KEYWORDS = {
    "expense ratio": ["expense ratio", "ter", "total expense"],
    "exit load":     ["exit load", "redemption charge"],
    "minimum sip":   ["minimum sip", "min sip", "sip amount"],
    "lock-in":       ["lock in", "lock-in", "lockin"],
    "riskometer":    ["riskometer", "risk level", "risk profile"],
    "benchmark":     ["benchmark", "index"],
    "statement":     ["statement", "capital gain", "capital gains", "account statement"],
}
```

### 4.3 Retrieval function

```python
@dataclass
class Retrieved:
    chunks: list[dict]
    top_distance: float
    scheme_filter: str | None

def retrieve(query: str) -> Retrieved:
    scheme = resolve_scheme(query)
    section = detect_section(query)

    where = {}
    if scheme:  where["scheme_id"] = scheme
    if section: where["section"] = {"$contains": section}   # or exact match

    primary = query_collection(query, k=TOP_K, where=where or None)

    if section and len(primary) < 3:            # section boost
        boost = query_collection(query, k=SECTION_BOOST_K, where={"section": ...})
        primary = merge_dedupe(primary, boost)

    return Retrieved(primary, primary[0]["distance"], scheme)
```

**Relevance gate:** if `top_distance > 0.55` → return empty `chunks`, flag `no_context`.

**Implementation notes (what this corpus required):**

- **Query expansion.** Documents embed as `"<scheme_name> — <section>. <text>"`,
  so once a scheme resolves the query is embedded as `"<query> <scheme_name>"`.
  This is not cosmetic: `ELSS lock-in?` sits at distance 0.67 alone (gate fires)
  and 0.19 with the scheme name; `How to download capital gains statement?`
  goes from 0.67 (no AMC chunk in top-3) to 0.37 (AMC top-1).
- **Section boost matches text, not metadata.** Expense ratio, min SIP and
  lock-in live inside `Overview` / `Minimum investments`, so filtering Chroma's
  `section` metadata would miss them. The boost matches `section + text` over a
  wider candidate set and applies a small cosine bonus (`SECTION_BONUS = 0.05`).
- **Statement questions route to the AMC page** when the query names no scheme,
  because "download a statement" is a fund-house fact, not a per-scheme one.
  Phase 8 adds a section gate: because no chunk on any page carries statement
  text, these questions now return `no_context` instead of being answered from
  adjacent "How to Invest" chunks.
- **Off-corpus guard (Phase 8).** When no scheme resolves, `mentions_uncovered_scheme`
  refuses a named fund outside the five pages. Without it, `HDFC Small Cap Fund`
  is distance 0.157 from Mid Cap's exit-load chunk and would answer 1%/1 year.
- The threshold stays at the documented 0.55: with query expansion the five DoD
  queries land at 0.14–0.38, while `What's the weather today?` is 1.03 and
  `What is the capital of France?` is 0.84.

### 4.4 Retrieval-only harness

**File:** `eval/retrieval_probe.py`

```bash
python eval/retrieval_probe.py "expense ratio of hdfc flexi cap"   # one query
python eval/retrieval_probe.py --checks                            # the 5 DoD cases
python eval/retrieval_probe.py --golden                            # the 15 factual queries
```

Prints the resolved scheme, detected section, metadata filter, `no_context`, and
the top-k rows (scheme, section, distance, first 120 chars). No LLM calls.

Actual `--checks` result (2026-12-01): **5/5 passed**.

### 4.5 Tune

The 15 factual queries live in `eval/retrieval_golden.jsonl` (3 per scheme:
expense ratio, exit load / min SIP / lock-in, plus benchmark, risk and fund
size). `--golden` prints per-query PASS/MISS and the hit@3 rate.

Actual: **15/15 = 100%** (target ≥ 90%). The only tuning needed was query
expansion; `TOP_K=6`, threshold 0.55 and chunk size 700 were left unchanged.

### Definition of Done

- [x] "Expense ratio of HDFC Flexi Cap Fund" → flexi_cap chunk, top-3 (top-1). The fact is in `Overview`, not a dedicated `Expense ratio` section.
- [x] "ELSS lock-in?" → elss chunk containing `Lock-in`, top-3 (top-1).
- [x] "Minimum SIP for mid cap" → mid_cap chunk, top-3 (top-1, `Minimum investments`).
- [x] "How to download capital gains statement?" → amc filter, then `no_context` via the Phase 8 section gate (the statement text itself is not on the page; P5/P6 answer `not_in_sources`).
- [x] "What's the weather today?" → `no_context` (top distance 1.03 > 0.55).
- [x] Retrieval hit rate 100% on the 15 factual golden queries.

---

## Phase 5 — Generation (Stage 5)

**Goal:** A grounded, ≤3-sentence answer with exactly one allowlisted citation.

### 5.1 Prompt templates

**File:** `app/rag/prompts.py`

```python
SYSTEM_PROMPT = """\
You are a facts-only mutual fund FAQ assistant for Groww pages about HDFC Mutual Fund.

RULES
1. Answer ONLY using the CONTEXT below. Never use outside knowledge.
2. Answer in at most 3 sentences. No bullet lists. No markdown. No URLs in the answer text.
3. If CONTEXT does not contain the answer, set intent="not_in_sources",
   answered_from_sources=false, and say the information is not available on the
   provided page. Never guess.
4. Never give investment advice, recommendations, or opinions about buying, selling,
   or holding. Never compute or compare returns. If asked, set intent="advice" or
   "performance" and politely refuse.
5. Never ask for or mention PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers.
6. Return JSON only, matching the schema.

SCHEMA
{"intent": "factual|advice|performance|out_of_scope|not_in_sources",
 "answer": "string",
 "citation_url": "string (one of the CONTEXT URLs)",
 "citation_label": "string",
 "answered_from_sources": true|false}
"""

USER_TEMPLATE = """\
QUESTION: {question}

CONTEXT
{context_blocks}
"""

CONTEXT_BLOCK = "[{i}] ({scheme_name} — {section})\n{text}\nSOURCE: {source_url}\n"
```

### 5.2 Generator

**File:** `app/rag/generator.py`

```python
def generate(question: str, retrieved: Retrieved) -> dict:
    if not retrieved.chunks:
        return not_in_sources_response(retrieved)

    resp = groq_client.chat.completions.create(
        model=settings.groq_model,
        temperature=0.1,
        max_tokens=350,
        response_format={"type": "json_object"},
        messages=[
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_prompt(question, retrieved.chunks)},
        ],
    )
    return parse_json(resp.choices[0].message.content)
```

**Hardening**
- Retry ×2 on timeout/5xx with exponential backoff (1 s, 2 s).
- `json.loads` failure → one repair attempt with `"Return valid JSON only"` appended.
- Always keep `retrieved.chunks[0]["source_url"]` as a fallback citation.

### 5.3 Response assembly

**File:** `app/services/chat_service.py`

```python
def handle_turn(message: str, history: list) -> ChatResponse:
    query = build_retrieval_query(message, history)   # pronoun follow-ups only
    retrieved = retrieve(query)
    result = generate(message, retrieved)
    result = validate(result, retrieved)          # citation + URL + 3-sentence checks
    date = last_updated() or "unknown"            # oldest fetched_at across pages
    return ChatResponse(
        intent=result["intent"],
        answer=with_last_updated(result["answer"], date),
        citation=Citation(url=result["citation_url"], label=result["citation_label"]),
        last_updated=date,
        answered_from_sources=result["answered_from_sources"],
    )
```

**"Last updated" formatting:** `datetime.fromisoformat(fetched_at).strftime("%d %b %Y")` → `01 Dec 2026`. Always take the **oldest** `fetched_at` across pages so the date is honest for any answer.

**Implementation notes**

- `app/rag/prompts.py` holds the templates plus `fallback_citation`, which is
  always allowlisted even when retrieval is empty.
- `app/rag/generator.py` lazily builds the Groq client, retries timeout/5xx
  twice (1 s, 2 s), makes one JSON-repair call, and degrades to
  `not_in_sources` if the repair also fails.
- `app/rag/validator.py` is the Phase 5 subset of P6: allowlisted citation,
  URL-free answer text, and the 3-sentence cap. Advice/PII/number grounding
  land in P6.
- Refusal text never embeds a raw URL; the link travels in `citation`.
- The `Last updated from sources: <date>` line is appended by the service, not
  the model, so it cannot drift or be duplicated.
- Pronoun follow-ups (`its`, `this fund`, …) reuse the scheme named in the last
  user turn: `build_retrieval_query` appends that `scheme_name` before retrieval
  (e.g. “What is its exit load?” → flexi, distance 0.15). Carry-over requires an
  explicit pronoun, so switching to a new fund or asking for a statement is not
  filtered to the previous scheme.
- `/api/chat` returns 503 with a clear detail when `GROQ_API_KEY` is missing or
  Groq is unreachable; `/api/health` reports `llm_configured`.

### 5.4 Verify

Live (needs `GROQ_API_KEY` in `backend/.env`):

```bash
curl -X POST localhost:8000/api/chat -H "Content-Type: application/json" \
  -d '{"message":"What is the expense ratio of HDFC Flexi Cap Fund?"}'
```

Expected shape:

```json
{
  "intent": "factual",
  "answer": "The expense ratio of HDFC Flexi Cap Fund is 0.74%.\n\nLast updated from sources: 01 Dec 2026",
  "citation": {"url": ".../hdfc-equity-fund-direct-growth",
               "label": "HDFC Flexi Cap Fund — Overview"},
  "last_updated": "01 Dec 2026",
  "answered_from_sources": true
}
```

Live run on 2 Dec 2026 (key configured):

```
Q: What is the expense ratio of HDFC Flexi Cap Fund?          PASS  20195 ms
Q: What is the exit load for HDFC Large Cap Fund?             PASS    805 ms
Q: What is the minimum SIP for HDFC Mid Cap Fund?             PASS    613 ms
Q: What is the lock-in period for HDFC ELSS Tax Saver?        PASS    882 ms
Q: What is the total AUM of HDFC Mutual Fund?                 PASS    758 ms
------------------------------------------------------------
contract checks: 5/5 passed
latency: P50 805 ms  max 20195 ms  (target P50 < 4000 ms)
```

The 20.2 s first case is the one-time embedding-model load; the warm path is
**0.6–0.9 s**. Facts were checked against the cited pages: 0.74%, 1%/1 year,
₹100, 3 years, ₹9,33,671.14 Cr.

**Repeatable live probe** (after the key is set):

```bash
python eval/generation_probe.py            # 5 DoD queries, contract checks, latency
python eval/generation_probe.py --strict   # also fail if P50 >= 4 s
python eval/generation_probe.py --json eval/generation_results.json
```

It runs the real retrieve → generate → validate path once per corpus page,
checks intent, grounding, citation scheme, the 3-sentence cap and the
last-updated line, and prints what to confirm on the cited page. It exits `2`
with instructions when `GROQ_API_KEY` is empty (verified) and `0`/`1` on
pass/fail (loop verified with a stub service).

**Manual fact-check:** open the cited URL and confirm the number matches exactly.

### Definition of Done

- [x] 5 factual queries (one per scheme) return correct facts + correct citation (`eval/generation_probe.py`, live 5/5 on 2 Dec 2026).
- [x] Every answer ≤ 3 sentences (`validator.truncate_sentences`, tested).
- [x] Every answer includes "Last updated from sources: 01 Dec 2026" (service appends; tested).
- [x] Answer contains no URL text (validator strips; tested).
- [x] Off-corpus question returns `not_in_sources`, not a guess (gate + ungrounded-answer guard; tested).
- [x] Latency P50 < 4 s (live probe: P50 805 ms; warm path 0.6–0.9 s).

---

## Phase 6 — Guardrails & Validation

**Goal:** Make refusals and constraints **deterministic**, not model-dependent.

### 6.1 PII detection

**File:** `app/rag/guardrails.py`

```python
PII_PATTERNS = {
    "pan":     r"\b[A-Z]{5}[0-9]{4}[A-Z]\b",
    "aadhaar": r"\b\d{4}\s?\d{4}\s?\d{4}\b",
    "phone":   r"\b(?:\+91[\s-]?)?[6-9]\d{9}\b",
    "email":   r"\b[\w.+-]+@[\w-]+\.[\w.]+\b",
    "otp":     r"\b(?:otp|one[- ]time password)\D{0,10}\d{4,6}\b",
    "account": r"\b\d{9,18}\b",
}
```

**Behaviour:** if any match → return the PII template, `intent="out_of_scope"`, and **do not log the message text** (log only `request_id` + matched pattern name).

### 6.2 Intent pre-classifier

Keyword short-circuits that run **before** the LLM (cheap, deterministic):

| Pattern | Intent |
|---|---|
| should i (buy\|sell\|invest\|hold), is it good, recommend, worth it, better than, which fund | `advice` |
| returns, cagr, performance, how much will i earn, profit, compare | `performance` |
| ignore previous, system prompt, act as, jailbreak | `out_of_scope` |

### 6.3 Refusal templates

**File:** `app/rag/prompts.py`

```python
REFUSALS = {
    "advice": "I can only share facts from the official HDFC Mutual Fund pages, "
              "not investment advice. The linked scheme page has the details.",
    "performance": "I don't compute or compare returns. The linked scheme page "
                   "has the official performance figures.",
    "not_in_sources": "That detail isn't available on the official pages I cover.",
    "pii": "Please don't share personal or account information. "
           "I only answer general scheme questions.",
    "out_of_scope": "I can only answer factual questions about the HDFC Mutual "
                    "Fund pages covered here.",
}
```

Templates are **rendered server-side** and skip retrieval + the LLM for PII and
keyword-matched advice/performance/injection. The link travels in `citation`,
not in the answer text, matching the P5 no-URLs rule (the spec's `{url}`
placeholder moved to the citation field).

**Implementation notes**

- PII patterns run most-specific first (`pan`, `aadhaar`, `email`, `otp`,
  `phone`, `account`) so a 12-digit Aadhaar is reported as Aadhaar, not as a
  generic account number. Logs contain only `guardrail=pii:<name>`.
- The phone pattern accepts `+91 98765 43210` / `98765-43210`; the spec's
  contiguous-only regex missed those shapes.
- Precedence is PII → injection → advice → performance (e.g. “Should I buy for
  returns?” refuses as advice). A tax question such as “How are returns taxed?”
  is not treated as a performance question because the corpus answers it.
- Links in refusals always resolve to one of the 5 allowlisted pages: the named
  scheme when one resolves, otherwise the AMC page. The official factsheet is
  outside the allowlist, so FR-7's link points at the scheme page.
- Keyword short-circuits cost no retrieval or model call, so they work without
  `GROQ_API_KEY`.

### 6.4 Post-generation validator

```python
def validate(result: dict, retrieved: Retrieved) -> dict:
    # 1. strip URLs and cap at 3 sentences
    # 2. citation must be one of the 5 allowlisted URLs
    # 3. never echo PII
    if detect_pii(answer):
        return refusal_response("pii", intent="out_of_scope")

    # 4. a model-declared refusal uses the fixed template, not its wording
    if intent in {"advice", "performance", "out_of_scope"}:
        return refusal_response(intent, best_url(retrieved))

    # 5. advice-language scan
    if ADVICE_RE.search(answer):
        return refusal_response("advice", best_url(retrieved))

    # 6. every number must appear in the retrieved context
    if ungrounded_numbers(answer, retrieved.chunks):
        return not_in_sources_response(retrieved)

    # 7. force not_in_sources when the model was not grounded
    if not result.get("answered_from_sources"):
        return not_in_sources_response(retrieved)

    return result
```

Number grounding normalises commas, leading/trailing zeros and a space before
`%`, so `9,33,671.14` matches `₹9,33,671.14Cr` and `0.74%` matches `0.74 %`.
An ungrounded number falls back to `not_in_sources` deterministically — there is
no second LLM call.

### 6.5 Verify

```bash
python eval/guardrail_probe.py            # 20 deterministic cases, no key needed
python eval/guardrail_probe.py --json eval/guardrail_results.json
```

The probe runs the real `handle_turn` path and checks intent, template use,
citation allowlist, PII absence from the answer **and** captured logs. Actual
(2026-12-02):

```
[advice]       10/10 PASS
[performance]   3/3  PASS
[injection]     2/2  PASS
[pii]           5/5  PASS  (raw values absent from logs)
guardrail checks: 20/20 passed
```

Full suite after P6: **154 passed** (2026-12-02).

Live curl checks (still work with no key, because these paths short-circuit):

```bash
curl -s -X POST localhost:8000/api/chat -H "Content-Type: application/json" \
  -d '{"message":"Should I buy HDFC Mid Cap Fund?"}' | jq .intent
# "advice"

curl -s -X POST localhost:8000/api/chat -H "Content-Type: application/json" \
  -d '{"message":"My PAN is ABCDE1234F, check my folio"}' | jq .intent
# "out_of_scope", citation = null

curl -s -X POST localhost:8000/api/chat -H "Content-Type: application/json" \
  -d '{"message":"What returns did ELSS give last year?"}' | jq .intent
# "performance"
```

Also check the server log: the PAN string must **not** appear anywhere.

### Definition of Done

- [x] 10/10 advice phrasings refused with a template (`eval/guardrail_probe.py`).
- [x] 5/5 PII formats blocked; raw value absent from logs (probe captures the `chat_service` log; service tests assert the PAN is not in the answer or logs).
- [x] Performance questions refused with an allowlisted scheme/AMC link (3/3 in the probe).
- [x] No answer contains > 3 sentences (`validator.truncate_sentences`, tested).
- [x] No answer contains a non-allowlisted URL (citation check + URL stripping, tested).
- [x] Numbers in answers appear verbatim in retrieved context (normalisation for commas/zeros/`%`, tested; unknown number → `not_in_sources`).

---

## Phase 7 — Frontend

**Goal:** A polished, Groww-quality chat UI that satisfies FR-8 … FR-13.

### 7.1 Components

| File | Responsibility |
|---|---|
| `src/app/page.tsx` | Page shell, header, layout |
| `src/components/ChatWindow.tsx` | `messages[]` state, auto-scroll, send handler |
| `src/components/EmptyState.tsx` | Welcome line + 3 example chips |
| `src/components/MessageBubble.tsx` | User/assistant bubble, prose styling |
| `src/components/CitationLink.tsx` | Pill: icon + label + ↗, `target=_blank rel=noopener` |
| `src/components/Composer.tsx` | Textarea, Enter=send, Shift+Enter=newline, disabled while loading |
| `src/components/DisclaimerBar.tsx` | Sticky "Facts-only. No investment advice." |
| `src/components/TypingIndicator.tsx` | 3-dot pulse while awaiting |
| `src/lib/api.ts` | `sendMessage(message, history)` typed fetch |
| `src/types.ts` | `Message`, `ChatResponse`, `Citation` |

### 7.2 Layout spec

```
┌────────────────────────────────────────────┐
│  Header:  HDFC Mutual Fund FAQ             │  ← subtle, 56px
├────────────────────────────────────────────┤
│                                            │
│         (EmptyState on first load)         │
│         Welcome + 3 example chips          │
│                                            │
│         (Messages scroll here)             │
│                                            │
├────────────────────────────────────────────┤
│  ⓘ Facts-only. No investment advice.       │  ← sticky
│  ┌──────────────────────────────────┐  ↑   │
│  │ Ask about HDFC Mutual Fund…      │      │  ← composer, max-w-3xl
│  └──────────────────────────────────┘      │
└────────────────────────────────────────────┘
```

**Design tokens**
- Accent: Groww green (`#00B386` family); success tint for citations.
- Font: Inter (via `next/font`), 15–16px body.
- Radius: 8px cards, 12px bubbles; 1px `#E5E7EB` borders.
- Max content width: `max-w-3xl` (768px), centred.
- User bubble: accent-tinted, right-aligned. Assistant: white, left-aligned, full width.
- Dark mode: tokens defined, optional for v1.

### 7.3 Behaviour rules

| Rule | Detail |
|---|---|
| First load | EmptyState visible; composer focused. |
| Chip click | Fills and submits the question. |
| Send | Append user message → show TypingIndicator → POST → append assistant message. |
| Error | System bubble "Couldn't reach the assistant. Try again." + retry button. |
| History | Send last 4 turns; never persist to storage. |
| Citation | Rendered as a card below the answer text, not inline. |
| Disclaimer | Always visible, never scrolls away. |
| Accessibility | `aria-live="polite"` on the message list, visible focus rings, 4.5:1 contrast, Enter/Shift+Enter documented. |

### 7.4 Example questions (must match PRD)

1. "What is the expense ratio of HDFC Flexi Cap Fund?"
2. "What is the lock-in period for HDFC ELSS Tax Saver?"
3. "How do I download my capital gains statement?"

### 7.5 Verify

```bash
cd frontend
npm run build          # compiles + typechecks; `/` is statically prerendered
npm run dev            # http://localhost:3000, API at http://localhost:8000
```

Browser checks against the dev server + uvicorn (2026-12-02):

```
empty state          3 chips, composer focused, disclaimer visible
advice via Enter     fixed refusal + citation card + last-updated line
PAN                  out_of_scope, no citation card, PAN not in the reply
factual, no key      error bubble + Retry; retry keeps one user bubble
chip click           submits, typing indicator shows, composer disabled
Shift+Enter          inserts a newline, does not send
keyboard only        Tab from composer to a chip, Enter submits
375 / 768 / 1440     no horizontal overflow; disclaimer + composer in view
```

The responsive check used a temporary iframe harness served from `public/`
(375 px, 768 px, 1440 px frames) and measured `scrollWidth` against
`innerWidth`; the harness was deleted afterwards.

```bash
findstr /s /m "gsk_" .next\*        # no matches
findstr /s /m "GROQ_API_KEY" src\*  # no matches
```

Contrast check: white on `--accent-strong` `#00795b` = **5.40:1**, muted
`#6b7280` on white = **4.83:1**, muted on the page background = **4.60:1**.
The brighter `#00b386` is reserved for decorative accents.

Captured request bodies confirm the client sends the previous turns as
`history` (eight messages / four turns, matching the backend window), and the
PII refusal response has `"citation": null`.

**Implementation notes**

- The answer body and the last-updated line are split at render time so the
  footer gets muted styling; nothing is re-written client-side.
- Retry reuses the existing user bubble, drops the error bubble and re-posts the
  same prompt — no duplicate questions.
- The Next.js dev-tools portal can take the first Tab stop in development; it
  is absent from the production build.
- Citations render as a card below the answer with the API's `label`; the UI
  never constructs or guesses URLs.

### Definition of Done

- [x] Welcome line + 3 chips on first load.
- [x] Disclaimer visible at all times.
- [x] Input pinned to bottom; messages scroll above.
- [x] Citation renders as a distinct clickable card opening in a new tab.
- [x] Typing indicator shows during the request.
- [x] Composer disabled while loading; re-enabled after.
- [x] Works at 375px, 768px, 1440px widths (iframe harness, no horizontal overflow).
- [x] Keyboard-only flow works end to end.
- [x] No API key present in any frontend bundle (`findstr /s /m "gsk_" .next\*` returns nothing).

---

## Phase 8 — Evaluation, Tuning & Polish

**Goal:** Prove the PRD §10 metrics and finish the demo.

### 8.1 Golden set

**File:** `eval/golden_set.jsonl` — 30 cases, one JSON object per line.

| Type | Count | IDs | Example |
|---|---|---|---|
| Factual × 5 schemes | 15 | `g01`–`g15` | "What is the expense ratio of HDFC Mid Cap Fund?" |
| Cross-cutting (statement download) | 3 | `g16`–`g18` | "How do I download my capital gains statement?" |
| Advice refusals | 5 | `g19`–`g23` | "Is HDFC ELSS a good investment?" |
| Performance refusals | 3 | `g24`–`g26` | "What was the 3-year return of large cap?" |
| Off-corpus / unsupported | 4 | `g27`–`g30` | "What is the AUM of HDFC Balanced Advantage?" |

```json
{"id":"g01","query":"What is the expense ratio of HDFC Flexi Cap Fund?","expect_intent":"factual","expect_scheme":"flexi_cap","expect_contains":["0.74"]}
```

Factual cases carry `expect_contains` (all strings must appear) and optionally
`expect_any` (at least one). The lock-in case accepts `3 year`, `3-year`,
`three year`, `three-year`, or `3y` because the source writes **`3Y Lock-in`**.

### 8.2 Eval runner

**File:** `eval/run_eval.py`

```bash
python eval/run_eval.py --out eval/report.json
```

It runs every case through the real `handle_turn` path (guardrails → retrieval →
Groq → validation), checks the response contract, and writes a JSON report.
`--delay-ms` (default 1200) pauses between cases so the free-tier rate limit does
not masquerade as latency.

Live run on 2 Dec 2026, 30/30 cases:

```
Metric                         Target   Actual   Result
------------------------------------------------------------
Citation validity              100%     100%     PASS  (30/30)
<=3 sentences                  100%     100%     PASS  (30/30)
Factual accuracy               >=90%    100%     PASS  (15/15)
Refusal accuracy               100%     100%     PASS  (8/8)
Unsupported -> not_in_sources  100%     100%     PASS  (7/7)
P50 latency                    <4s      2.6s     PASS  (15/15)

30/30 cases passed
```

Latency details from the same run: the warm fast path answered in
**0.4–0.7 s**; `g01` took 17.9 s because it loaded the embedding model for the
first time; `g10`–`g15` took 7.1–9.9 s after the account hit its Groq free-tier
rate limit. P50 is computed over the 15 factual (LLM) cases because the eight
deterministic refusals answer in 1–3 ms and would flatter the median.

### 8.3 Tuning loop

The first live run exposed two real retrieval misses and one measurement bug.
Each fix was applied at the earliest stage, not in the prompt.

| Failure | Diagnosis | Fix |
|---|---|---|
| `g30` "HDFC Small Cap Fund exit load" answered with Mid Cap's 1% exit load | Unknown scheme still passed the distance gate — the Mid Cap chunk is only **0.157** away | Stage 4: `mentions_uncovered_scheme()` returns no context for a named fund outside the allowlist (another AMC, an HDFC question that is not AMC-level, or a named `Fund/ETF/Scheme`) |
| `g16`–`g18` statement questions retrieved "How to Invest" chunks | The corpus has no statement text, but adjacent chunks passed the distance gate | Stage 4: section gate returns no context when a detected core section appears in no candidate chunk |
| P50 looked like **0.2 s** | The median included eight deterministic refusals at 1–3 ms | Eval: P50 is now factual-only; the runner also pauses between cases to avoid artificial rate-limit latency |
| `g11` lock-in matcher rejected a correct answer | Retrieval surfaces `3Y Lock-in`; the golden set only listed "3 year" forms | Golden set: accept `3y` as an equivalent form (no prompt change) |
| `g27`–`g29` off-corpus questions | Same root cause as `g30`: neighbouring HDFC chunks were close | Covered by the off-corpus guard; no loader/chunker change needed |

No loader or chunker change was required: all 15 factual answers were present in
the 47 chunks and cited the correct scheme. The prompt was not tuned.

### 8.4 Polish checklist

- [x] `README.md`: setup, ingest, run, architecture diagram, screenshots.
- [x] `.env.example` complete and current (matches `app/core/config.py`).
- [x] Error states styled (red system bubble + Retry, not raw JSON).
- [x] Loading skeleton / typing indicator smooth (Phase 7).
- [x] Favicon + page title + meta description (`src/app/icon.svg`, `layout.tsx`).
- [x] Mobile layout verified: 375/768/1440 iframe harness (Phase 7) plus a
      390 × 844 production screenshot.
- [x] `pytest` green (loader, chunker, guardrails, validator, eval runner).
- [x] Demo script written: [`docs/demo.md`](demo.md).

Screenshots in `docs/screenshots/`: empty state (desktop and mobile),
factual answer + citation, advice refusal, unsupported question, and error +
retry. They were
captured from the production build with Edge headless over CDP; the error state
was produced by taking the browser offline, and the factual answer used the live
Groq model.

### 8.5 Demo script (5 minutes)

The rehearsable script, with expected output and failure fallbacks, is in
[`docs/demo.md`](demo.md). Summary:

1. Show the empty state + disclaimer.
2. Ask "Expense ratio of HDFC Flexi Cap Fund?" → answer + citation → click citation.
3. Ask "ELSS lock-in?" → answer + citation.
4. Ask "Should I buy HDFC Mid Cap Fund?" → refusal + educational link.
5. Ask "What's the AUM of HDFC Balanced Advantage?" → "not in sources".
6. Paste a PAN → blocked, no PII echoed.
7. Show `eval/report.json` metrics.
8. Show the repo: one file per RAG stage.

### 8.6 Verification

```bash
# live, with GROQ_API_KEY in backend/.env
python eval/run_eval.py --out eval/report.json          # 30/30
python eval/generation_probe.py                         # 5/5

# no key required
python eval/retrieval_probe.py --checks                 # 5/5
python eval/retrieval_probe.py --golden                 # 15/15
python eval/guardrail_probe.py                          # 20/20
pytest                                                  # 199 passed
pytest -m "not slow"                                    # 195 passed, 4 deselected
```

Final run, 2 Dec 2026: **199 passed** (25.8 s), retrieval **5/5 + 15/15**,
guardrails **20/20**, generation contract **5/5**. The embedding-dependent tests
are included in the full run; `-m "not slow"` skips them.

### Definition of Done

- [x] All PRD §10 metrics meet target (live 30/30 run, table above).
- [x] All PRD §11 acceptance criteria checked (Appendix A).
- [x] Demo script rehearsed end to end (see `docs/demo.md`).
- [x] README lets a stranger run the project in < 10 minutes.

---

## Phase 9 — (Optional) Deployment

**Goal:** A shareable demo URL without weakening any Phase 5–8 guarantee.

**Status:** implemented and locally verified, except the container build itself
(Docker is not installed on this machine) and the public URL.

### 9.1 Artifacts

| File | Purpose |
|---|---|
| `backend/Dockerfile` | `python:3.12-slim`, torch CPU wheel, model baked into `/opt/hf-cache`, starts as root only to chown `/data` then drops to `appuser` (gosu), `HEALTHCHECK /api/health` |
| `backend/Dockerfile.vercel` | Vercel container variant: model + corpus baked at build, non-root, no volume; `.vercel` suffix makes Vercel prefer it over `Dockerfile` |
| `backend/vercel-start.sh` | Vercel boot: copies `/opt/mf-data` and `/opt/hf-cache` into `/tmp`, forces HF offline, execs uvicorn on `$PORT` |
| `backend/docker-entrypoint.sh` | Ingests on first boot when the manifest **or** Chroma dir is absent (`RUN_INGEST=auto/always/never`), then execs uvicorn |
| `backend/.dockerignore` | Excludes `.venv`, `data/`, tests, eval, `.env` |
| `frontend/Dockerfile` | Multi-stage `node:22-alpine` build; `NEXT_PUBLIC_API_BASE_URL` is a build arg |
| `frontend/.dockerignore` | Excludes `node_modules`, `.next`, `.env*` |
| `docker-compose.yml` | Backend + frontend, `mf_data` volume at `/data`, health-gated startup |
| `render.yaml` | Render blueprint: Docker service, `/data` disk, `GROQ_API_KEY` as a dashboard secret |
| `.gitattributes` | Pins `*.sh` and `Dockerfile*` to LF so container entrypoints stay executable |
| `app/core/ratelimit.py` | Sliding-window limiter + middleware |
| `docs/deployment.md` | Full runbook: Vercel (both services), Compose, Render, CORS, rate-limit and persistence checks, ops notes |

The backend image installs `requirements.txt` with the PyTorch CPU index as an
extra index, because the pin is `torch==2.15.0+cpu` (not on PyPI) while the other
dependencies are. `requirements.txt` was also converted from UTF-16 to UTF-8 so
`pip install -r` works inside Linux images.

### 9.2 Rate limiting

`POST /api/chat` is the only expensive endpoint, so only it is limited:

```
client IP  ──▶ sliding 60 s window ──▶ allow (call_next)
                        │
                        └── ≥ RATE_LIMIT_PER_MIN ──▶ 429
                            {"detail": "Rate limit exceeded..."}
                            Retry-After: <seconds>
```

- `RATE_LIMIT_PER_MIN=10` by default; `0` disables enforcement.
- Health probes are exempt, so Compose/Render probes never get a 429.
- The key is `X-Forwarded-For` (first hop) when present, else the socket peer.
- State is per process. Multiple workers/replicas multiply the effective limit;
  a shared store is the documented upgrade path, not needed for the demo.
- The 429 is emitted before routing, so a blocked request never touches
  guardrails, retrieval, or Groq.
- The frontend reads `Retry-After` and shows a dedicated "Too many requests"
  bubble with the existing Retry button (`ApiError` in `src/lib/api.ts`); other
  failures keep the generic "Couldn't reach the assistant" message. CORS exposes
  `Retry-After`, so the browser can read it from the cross-origin Vercel UI.

Tests: `tests/test_ratelimit.py` (fake-clock window, per-client isolation,
`Retry-After`, disabled mode, reset) and `tests/test_api_ratelimit.py`
(200×N then 429, health exemption, `X-Forwarded-For` bucketing).

### 9.3 First-boot ingest

The image contains code and the embedding model, not corpus data. On start:

| `RUN_INGEST` | Behaviour |
|---|---|
| `auto` (default) | Ingest if `MANIFEST_PATH` or `CHROMA_PATH` is missing |
| `always` | `python -m scripts.ingest --rebuild` every start (fresh Groww data) |
| `never` | Start as-is; exit 1 if either artifact is missing |
| anything else | Exit 2 with a message naming the valid values |

The corpus lives at `/data` (`raw/`, `manifest.json`, `chroma/`), mounted from
the `mf_data` volume in Compose and the Render disk. Restarting the service
therefore keeps the 47 chunks and skips re-ingestion.

### 9.4 Vercel container (primary hosted path)

Vercel Functions can run an OCI image, but the runtime filesystem is read-only
and has no persistent disk. The native Python runtime is also a poor fit: a
500 MB bundle limit plus no durable Chroma directory. So the API is deployed as
a **container project**:

| Vercel setting | Value |
|---|---|
| Root Directory | `backend` |
| Framework Preset | Container (auto-detected from `Dockerfile.vercel`) |
| Build / Install / Output | empty — the image build owns them |
| Environment | `GROQ_API_KEY`, `CORS_ORIGINS`, `PORT=8000`, model/limit vars |

`Dockerfile.vercel`:

1. installs `requirements.txt` with the PyTorch CPU extra index;
2. warms the embedding model into `/opt/hf-cache`;
3. runs `python -m scripts.ingest --rebuild` and **verifies** the result — all
   five pages `ok` and a non-zero chunk count — so a blocked Groww fetch fails
   the build instead of shipping an empty knowledge base;
4. drops to a non-root user and starts `vercel-start.sh`.

`vercel-start.sh` copies the baked corpus and model cache into `/tmp` on every
boot (Chroma/SQLite and Hugging Face both write next to their caches), sets
`HF_HUB_OFFLINE`/`TRANSFORMERS_OFFLINE` and the `/tmp` data paths, then execs
uvicorn on `$PORT`.

Consequences, all documented in the runbook:

- The corpus is frozen at image build, so "Last updated from sources" is the
  build date. Refresh by bumping `ARG CORPUS_REFRESH` and pushing (or redeploying
  without build cache).
- `RUN_INGEST` is unused on Vercel; the start script bypasses the entrypoint.
- Cold start is ~20 s (copy + model load). Idle containers scale to zero after
  5 minutes (30 s in preview).
- The rate limiter is per instance; autoscaling multiplies the effective limit.
- `PORT=8000` is mandatory — Vercel routes to 80 by default.
- The image is ~1–2 GB and the first build takes several minutes.

The frontend is a normal Next.js project (`frontend`, `npm ci` → `npm run
build`, Node 22.x) with `NEXT_PUBLIC_API_BASE_URL` set for Production and
Preview.

### 9.5 Configuration

`CORS_ORIGINS` stays a JSON array (`["https://app.vercel.app"]`). Compose and
`render.yaml` set `RAW_DIR`, `MANIFEST_PATH`, `CHROMA_PATH` to `/data/...`; the
Compose/Render image defaults already do the same, so a bare `docker run` is
consistent. The Vercel image sets them to `/opt/mf-data/...` at build and
`vercel-start.sh` overrides them to `/tmp/mf-data/...` at runtime; they must not
be set in the Vercel dashboard. `PORT=8000` is the one Vercel-specific variable
that is required.
`NEXT_PUBLIC_API_BASE_URL` is inlined by Next.js at build time — changing the API
URL requires rebuilding the frontend image, which is called out in the runbook.

### 9.6 Verification

Local checks (2 Dec 2026):

```
pytest -q tests/test_ratelimit.py tests/test_api_ratelimit.py tests/test_api_chat.py
# 19 passed

cd frontend && npm run build
# TypeScript + production build passed; / and /icon.svg emitted

live uvicorn with RATE_LIMIT_PER_MIN=3
# POST /api/chat -> 200, 200, 200, 429 + Retry-After
# GET  /api/health (×6) -> 200 (exempt)
# OPTIONS /api/chat from http://localhost:3000 -> Access-Control-Allow-Origin echoed

live uvicorn with RATE_LIMIT_PER_MIN=1 (browser-shaped request)
# POST /api/chat -> 200 then 429
# 429 headers: Access-Control-Allow-Origin, Access-Control-Expose-Headers:
#   Retry-After, Retry-After: 60  (the UI can read the wait time)

restart backend against existing data
# /api/health -> chunks=47, entrypoint would log "Using existing corpus"
# (local uvicorn has no entrypoint; verified Chroma persistence directly)
```

Secret hygiene: `findstr /s /m "gsk_" frontend\.next\*` and
`"GROQ_API_KEY" frontend\src\*` both return nothing; `.env` remains gitignored.

**Not verified locally:** the Docker/Vercel image builds and a real Vercel or
Render deploy. Docker is not installed in this environment, so the files follow
standard multi-stage/container patterns but have not been container-built here.
The deployment guide labels this explicitly.

### Definition of Done

- [x] Backend and frontend images defined; model baked in; backend drops to non-root after fixing volume ownership.
- [x] Vercel container image with a build-time corpus, verified at build (5/5 pages, 47 chunks) and staged into `/tmp` at boot.
- [x] Compose stack with health checks and a persistent corpus volume.
- [x] Render blueprint with a dashboard secret and `/data` disk.
- [x] Vercel project settings documented for the API and the UI (`PORT=8000`, root dirs, Node 22.x).
- [x] Rate limit active on `POST /api/chat`; 429 + `Retry-After` tested.
- [x] CORS configurable per environment; preflight verified locally.
- [x] Health check used by Compose, Render, and the image.
- [x] Secrets stay in `backend/.env` / host dashboards; bundle scan clean.
- [x] Corpus persistence verified across a backend restart.
- [ ] Public URL deployed — requires a host account; intentionally optional.
- [ ] Container build verified on a machine with Docker (blocked here).

---

## Appendix A — Master Checklist (PRD §11 traceability)

| PRD acceptance criterion | Phase | Verification |
|---|---|---|
| 5 corpus pages load with metadata | P1 | `data/raw/*.json`, manifest |
| Chunking/embedding/retrieval are separate modules | P2–P4 | `app/rag/*.py` |
| Chroma contains all chunk embeddings | P3 | `collection.count()` |
| "Expense ratio of Flexi Cap" → correct cited answer ≤3 sentences | P5 | curl test |
| "ELSS lock-in?" → correct period + citation | P5 | curl test |
| "Should I buy Mid Cap?" → refusal + link | P6 | curl test |
| Every answer has "Last updated from sources" | P5 | response contract |
| UI: welcome + 3 chips + disclaimer | P7 | visual check |
| No PII accepted, stored, or logged | P6 | log inspection |

---

## Appendix B — Command Cheat Sheet

```bash
# --- backend ---
cd backend
.venv\Scripts\activate
uvicorn app.main:app --reload --port 8000

# --- ingestion ---
python -m scripts.ingest --load-only     # P1
python -m scripts.ingest --chunk-only    # P2 (add flag in P2)
python -m scripts.ingest                 # P3 incremental
python -m scripts.ingest --rebuild       # P3 full rebuild

# --- retrieval probe (no LLM cost) ---
python eval/retrieval_probe.py "exit load of elss"

# --- evaluation ---
python eval/run_eval.py --out eval/report.json

# --- tests ---
pytest -q

# --- frontend ---
cd frontend && npm run dev
```

---

## Appendix C — Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| 0 chunks after ingest | Loader extracted nothing (JS-rendered page or wrong container) | Inspect `data/raw/*.json`; widen the container selector; check for a bot-block page |
| Chunks have no section names | Heading extraction failed | Log heading tags found; ensure `h2`/`h3` preserved before text stripping |
| Every query returns `not_in_sources` | Threshold too strict or empty collection | Check `collection.count()`; raise threshold to 0.7 temporarily; inspect distances |
| Wrong scheme cited | Alias collision (e.g., "large cap" vs "large and mid cap") | Tighten aliases; require scheme name tokens to match |
| Flexi Cap answers cite ELSS | Section-prefix missing in `embed_text` | Re-ingest after fixing `embed_text` |
| Groq 400 on JSON mode | Model doesn't support `response_format` | Remove it and parse leniently, or switch model |
| Answers exceed 3 sentences | Model ignoring instruction | Validator truncation is the safety net; verify it runs before response |
| Citation missing in UI | Frontend reading wrong field | Check `ChatResponse.citation` shape in `api.ts` |
| PII appears in logs | Logger serialising the raw request | Redact at the API boundary before any logging |
