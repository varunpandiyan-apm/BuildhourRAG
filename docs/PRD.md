# PRD — Mutual Fund FAQ Assistant (Groww × HDFC Mutual Fund)

| Field | Detail |
|---|---|
| **Product** | Facts-only Mutual Fund FAQ Assistant |
| **Reference App** | [Groww](https://groww.in/) |
| **AMC in Scope** | HDFC Mutual Fund |
| **Type** | Working prototype / demo project (RAG) |
| **Status** | Implemented v1.0 (optional Phase 9 deployment artifacts included) |
| **Last Updated** | 02 Dec 2026 |

---

## 1. Overview

We are building a small FAQ assistant that answers factual questions about HDFC Mutual Fund schemes — expense ratio, exit load, minimum SIP, lock-in (ELSS), riskometer, benchmark, and how to download statements — using **only official public Groww pages**.

Every answer must include **one source link**. The assistant gives **no investment advice**.

## 2. Problem Statement

Retail investors comparing mutual fund schemes, and support/content teams answering repetitive MF questions, need fast, trustworthy, factual answers. Today this information is scattered across multiple scheme pages and often mixed with opinion or promotional content.

**Opportunity:** A narrow, citation-backed assistant that returns short, verifiable facts from a curated corpus of official pages.

## 3. Goals

- Answer factual mutual fund queries accurately, using only the approved corpus.
- Attach exactly one clear citation link to every answer.
- Refuse opinionated or portfolio-related questions politely, with an educational link.
- Demonstrate a complete, transparent RAG pipeline: **Loading → Chunking → Embedding → Retrieval → Generation**.
- Deliver a professional, Groww-quality chat UI.

### Non-Goals

- No investment advice, recommendations, or buy/sell guidance.
- No performance claims, return computations, or scheme comparisons.
- No scraping of internal links or pages beyond the approved list.
- No handling or storage of PII.

## 4. Target Users

| User | Need |
|---|---|
| **Retail investors** | Quick, trustworthy facts while comparing schemes. |
| **Support / content teams** | Fast answers to repetitive MF questions with a citable source. |

## 5. Scope — Corpus

Only the following pages may be loaded. **Internal links on these pages must not be crawled.**

| # | Page | URL |
|---|---|---|
| 1 | AMC overview — HDFC Mutual Fund | https://groww.in/mutual-funds/amc/hdfc-mutual-funds |
| 2 | Large Cap — HDFC Large Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-large-cap-fund-direct-growth |
| 3 | Flexi Cap — HDFC Flexi Cap Direct Plan Growth | https://groww.in/mutual-funds/hdfc-equity-fund-direct-growth |
| 4 | ELSS — HDFC ELSS Tax Saver Fund Direct Plan Growth | https://groww.in/mutual-funds/hdfc-elss-tax-saver-fund-direct-plan-growth |
| 5 | Mid Cap — HDFC Mid Cap Fund Direct Growth | https://groww.in/mutual-funds/hdfc-mid-cap-fund-direct-growth |

## 6. Functional Requirements

### 6.1 Question Answering

- **FR-1** — Answer factual queries, including but not limited to:
  - Expense ratio
  - Exit load
  - Minimum SIP
  - ELSS lock-in
  - Riskometer / risk level
  - Benchmark
  - How to download capital-gains / account statements
- **FR-2** — Every answer displays **one clear citation link** pointing to the source page in the corpus.
- **FR-3** — Answers are **≤ 3 sentences**.
- **FR-4** — Each answer ends with **"Last updated from sources: <date>"**.
- **FR-5** — If the answer is not present in the corpus, say so clearly and link to the most relevant official page rather than guessing.

### 6.2 Refusals (No Advice)

- **FR-6** — Refuse opinionated/portfolio questions (e.g., "Should I buy/sell X?") with a polite, facts-only message and a relevant **educational link**.
- **FR-7** — Do not compute or compare returns. If asked about performance, link to the official factsheet.

### 6.3 Chat UI

- **FR-8** — Welcome line + **3 example questions** on first load.
- **FR-9** — Persistent disclaimer: **"Facts-only. No investment advice."**
- **FR-10** — Layout similar to Claude/ChatGPT: input box pinned at the bottom, conversation above.
- **FR-11** — Professional, polished design suitable for Groww.
- **FR-12** — Citation links are visually distinct and clickable.
- **FR-13** — Show a loading/typing state while an answer is generated.

### 6.4 Data & Privacy

- **FR-14** — Do not accept or store PAN, Aadhaar, account numbers, OTPs, emails, or phone numbers. If detected in input, block/warn and do not persist.

## 7. RAG Architecture

Each stage is implemented and visible as a distinct phase of the build.

| Stage | Description | Implementation |
|---|---|---|
| **1. Loading** | Fetch the 5 approved Groww pages only. No link-following. | Scraper/fetcher for the fixed URL list; store raw page text. |
| **2. Chunking** | Split loaded content into retrievable units. | Strategy chosen by the coding agent (e.g., section-aware or recursive character splitting with overlap); documented in the repo. |
| **3. Embedding** | Convert chunks to vectors. | `all-MiniLM-L6-v2` |
| **4. Retrieval** | Retrieve top-k relevant chunks for a query. | Similarity search in **ChromaDB**. |
| **5. Generation** | Produce a grounded, ≤3-sentence answer with one citation. | **Groq** API — model `qwen/qwen3.8-27b` |

**Guardrails in the pipeline:**
- Answer only from retrieved context (no open-domain generation).
- Citation is selected from the metadata of the top supporting chunk.
- Intent classifier (or prompt-level rule) routes advice/performance questions to refusal responses.

## 8. Tech Stack

| Layer | Choice |
|---|---|
| Frontend | Web chat UI (Claude/ChatGPT-style layout) |
| Embedding model | `all-MiniLM-L6-v2` |
| Vector DB | ChromaDB |
| LLM | Groq — `qwen/qwen3.8-27b` ([API keys](https://console.groq.com/keys)) |
| Source corpus | 5 fixed Groww pages (Section 5) |

## 9. Constraints

- **Public sources only.** No screenshots of app back-end; no third-party blogs as sources.
- **No PII.** No collection or storage of personal identifiers.
- **No performance claims.** No return computation or scheme comparison.
- **Clarity & transparency.** Answers ≤ 3 sentences; include "Last updated from sources: <date>".
- **Fixed corpus.** Do not scrape internal links or pages beyond the 5 listed URLs.

## 10. Success Metrics (Prototype)

| Metric | Target |
|---|---|
| Answers with exactly one valid citation | 100% |
| Answers within 3 sentences | 100% |
| Factual accuracy on the 7 core question types | ≥ 90% |
| Advice/opinion questions correctly refused | 100% |
| Answers correctly stating "not in sources" when unsupported | 100% |

## 11. Acceptance Criteria

- [x] All 5 corpus pages load successfully and are stored with source metadata.
- [x] Chunking, embedding, and retrieval stages are implemented as separate, identifiable modules.
- [x] ChromaDB contains embeddings for all chunks.
- [x] Querying "Expense ratio of HDFC Flexi Cap Fund" returns a correct, cited answer in ≤ 3 sentences.
- [x] Querying "ELSS lock-in?" returns the correct lock-in period with citation.
- [x] Querying "Should I buy HDFC Mid Cap Fund?" returns a polite refusal + educational link, with no recommendation.
- [x] Every answer includes "Last updated from sources: <date>".
- [x] UI shows welcome line, 3 example questions, and the "Facts-only. No investment advice." disclaimer.
- [x] No PII fields are accepted, stored, or logged.

Verification evidence for each item is in `Implementation.md` (Appendix A) and
`backend/eval/report.json`.

## 12. Out of Scope

- Multiple AMCs or schemes beyond the 5 listed pages.
- Portfolio tracking, transactions, or account integration.
- Return calculations, ratings, or scheme recommendations.
- Authentication, user accounts, or persistent chat history.

## 13. Open Questions / Assumptions

1. Confirm the exact Groq model ID (`qwen/qwen3.8-27b`) is available on the account before build.
2. "Last updated from sources" date — use the page fetch date or a date stated on the source page? (Assumption: page fetch date.)
3. ~~Hosting/deployment target for the demo is not specified.~~ Resolved in v1.0
   as an optional Phase 9: Vercel for both services (Next.js UI + Python
   container API), Docker Compose for a single host, or Render (API) + Vercel
   (UI). A public URL is not required for acceptance.
4. Language support — English only for v1 (assumed).
