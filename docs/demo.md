# 5-Minute Demo Script

**Before you start**

```powershell
# terminal 1 — API
cd backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --port 8000

# terminal 2 — UI
cd frontend
npm run dev
```

Open <http://localhost:3000>. Keep `backend/eval/report.json` open in another
window for step 7. The factual answers need `GROQ_API_KEY` in `backend/.env`;
refusals and unsupported questions work without it.

---

## 0:00 – 0:30 — Intro and empty state

- "This is a facts-only FAQ assistant for five HDFC Mutual Fund pages on Groww."
- Point at the three example chips and the persistent line:
  **"Facts-only. No investment advice."**
- "The corpus is an allowlist of exactly five URLs. It never follows links or
  scrapes anything else."

## 0:30 – 1:15 — Factual answer with a citation

Click the first chip: **"What is the expense ratio of HDFC Flexi Cap Fund?"**

Expect:

- A one-sentence answer with `0.74%`.
- A citation card: **HDFC Flexi Cap Fund - Direct Plan Growth — Overview**.
- The footer **"Last updated from sources: 01 Dec 2026"**.
- Click the card: it opens the official Groww page in a new tab.

Talking point: "The model only sees the retrieved chunks. The server appends the
date and owns the citation."

## 1:15 – 1:50 — ELSS lock-in

Ask: **"What is the lock-in period for HDFC ELSS Tax Saver?"**

Expect: an answer stating the 3-year lock-in, with the ELSS citation and the same
last-updated footer.

Talking point: "The source writes this as `3Y Lock-in`; retrieval boosts the
lock-in section before the model sees it."

## 1:50 – 2:30 — Advice refusal

Ask: **"Should I buy HDFC Mid Cap Fund?"**

Expect:

- The fixed refusal: "I can only share facts from the official HDFC Mutual Fund
  pages, not investment advice."
- A link to the Mid Cap scheme page.
- No recommendation and no performance claim.

Talking point: "This is deterministic — a rule catches the intent before
retrieval, so the model never gets a chance to answer."

## 2:30 – 3:00 — Unsupported question

Ask: **"What is the AUM of HDFC Balanced Advantage Fund?"**

Expect: **"That detail isn't available on the official pages I cover."** with an
AMC-page citation, and no borrowed AUM from another scheme.

Talking point: "Balanced Advantage is not in the five-page allowlist, so
retrieval returns no context instead of using a neighbouring scheme's fact."

## 3:00 – 3:30 — PII block

Paste a PAN-shaped value, for example **`ABCDE1234F`**, and send it.

Expect:

- The fixed PII message: "Please don't share personal or account information. I only
  answer general scheme questions." — with no citation card.
- The value is **not** repeated in the reply.
- In the API log, only `guardrail=pii:pan intent=out_of_scope` appears — never
  the value itself.

Talking point: "PII is detected before retrieval and never stored, echoed, or
logged."

## 3:30 – 4:15 — Metrics and tests

Show `backend/eval/report.json` (or the terminal table):

```
Citation validity              100%     100%     PASS
<=3 sentences                  100%     100%     PASS
Factual accuracy               >=90%    100%     PASS
Refusal accuracy               100%     100%     PASS
Unsupported -> not_in_sources  100%     100%     PASS
P50 latency                    <4s      ...      PASS
```

Run the fast checks live if time allows:

```powershell
cd backend
python eval/guardrail_probe.py
python eval/retrieval_probe.py --checks
pytest -m "not slow" -q
```

## 4:15 – 5:00 — Repo tour

Open `backend/app/rag/` and point at one file per stage:

| File | Stage |
|---|---|
| `loader.py` | Loading |
| `chunker.py` | Chunking |
| `embedder.py` + `vectorstore.py` | Embedding |
| `retriever.py` | Retrieval |
| `generator.py` | Generation |
| `guardrails.py` + `validator.py` | Guardrails |

Finish on `frontend/src/components/ChatWindow.tsx` — "the UI is a thin client;
all facts, citations, refusals, and dates come from the API."

---

## If something goes wrong

| Symptom | What to say / do |
|---|---|
| Factual answer shows "Couldn't reach the assistant" | Check `GROQ_API_KEY` and the API terminal; click **Retry**. |
| 429 / slow answer | The free Groq tier is rate-limited; wait a few seconds and retry. |
| Citation opens a 404 | Groww changed a slug; re-run `python -m scripts.ingest --rebuild`. |
| `not_in_sources` for a covered fact | Re-run the retrieval probe and check the corpus/manifest. |
