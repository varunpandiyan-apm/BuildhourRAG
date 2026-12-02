# Deployment

Phase 9 is optional: the project is complete without a public URL. This guide
covers the two supported ways to share it — one command with Docker Compose, or
the Render (API) + Vercel (UI) split.

> **Environment note:** Docker is not installed on the machine where this project
> was built, so the image files and compose stack are provided but were **not
> container-built locally**. Everything that could be verified without Docker was:
> the rate limiter, CORS, health checks, persistence across a backend restart, and
> secret hygiene (see [Verification](#verification)).

---

## 1. What runs where

```
Browser
  │
  ▼
Frontend (Next.js)  ──NEXT_PUBLIC_API_BASE_URL──▶  Backend (FastAPI)  ──▶  Groq API
localhost:3000 / Vercel                            localhost:8000 / Render
                                                          │
                                                          ├── /data/manifest.json
                                                          ├── /data/raw/*.json
                                                          └── /data/chroma/   (persistent volume)
```

- The embedding model is baked into the backend image, so no model volume and no
  first-request download.
- Chroma is embedded in the backend process; only its directory needs to survive
  restarts.
- The frontend is a static/SSR client. It holds no secrets.

---

## 2. Option A — Docker Compose (single host)

**Prerequisites:** Docker Desktop/Engine with Compose v2 and a Groq API key.

```powershell
# 1. Backend config (the compose stack reads this file)
cd backend
copy .env.example .env
#    set GROQ_API_KEY=... in backend/.env
cd ..

# 2. Build and start
docker compose up --build
```

Open <http://localhost:3000>. On the first boot the backend container has no
`/data/manifest.json` or `/data/chroma`, so the entrypoint runs
`python -m scripts.ingest --rebuild` (fetches the five pages, chunks, embeds,
writes Chroma), then starts uvicorn. This adds a few minutes; later boots reuse
the `mf_data` volume. With `RUN_INGEST=never`, an incomplete volume exits 1
instead of serving an empty knowledge base.

```powershell
docker compose ps                 # both healthy
docker compose logs -f backend    # ingest + request logs (JSON)
```

Useful controls:

| Goal | Command |
|---|---|
| Force fresh Groww data | `$env:RUN_INGEST="always"; docker compose up -d --build` |
| Change the public rate limit | `$env:RATE_LIMIT_PER_MIN="30"; docker compose up -d` |
| Point the UI at another API | `$env:NEXT_PUBLIC_API_BASE_URL="https://api.example.com"; docker compose build frontend` |
| Stop | `docker compose down` |
| Stop and delete corpus | `docker compose down -v` |

`CORS_ORIGINS` defaults to `["http://localhost:3000"]`; override it with a JSON
array when the UI is served from another origin.

---

## 3. Option B — Render + Vercel

### 3.1 Backend on Render

1. Push the repository to GitHub.
2. Render → **New → Blueprint** → select the repo. `render.yaml` creates a Docker
   web service named `hdfc-mf-faq-api` with a 2 GB disk mounted at `/data`.
3. Set `GROQ_API_KEY` in the Render dashboard (the blueprint marks it `sync: false`,
   so it is never stored in the repo).
4. Deploy. First boot ingests the corpus into `/data`; later deploys reuse the disk.
5. Note the URL, for example `https://hdfc-mf-faq-api.onrender.com`.

Render free instances sleep on idle and do not support disks; the blueprint uses
the `starter` plan for that reason. If you deploy without a disk, set
`RUN_INGEST=always` so every cold start rebuilds the corpus.

### 3.2 Frontend on Vercel

1. Vercel → **Add New → Project** → import the repo.
2. Set **Root Directory** to `frontend`.
3. Add environment variable `NEXT_PUBLIC_API_BASE_URL` =
   `https://hdfc-mf-faq-api.onrender.com`.
4. Deploy.

### 3.3 Close the CORS loop

Set the backend's `CORS_ORIGINS` to the Vercel URL (JSON array) and redeploy:

```dotenv
CORS_ORIGINS=["https://your-frontend.vercel.app"]
```

If you use a Vercel preview URL, either add it to the array or lock the demo to
the production domain.

---

## 4. Environment variables

| Variable | Default | Where | Notes |
|---|---|---|---|
| `GROQ_API_KEY` | — | backend secret | Never in the frontend or the repo |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | backend | |
| `GROQ_TEMPERATURE` | `0.1` | backend | |
| `GROQ_MAX_TOKENS` | `350` | backend | |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | backend | Baked into the image |
| `HF_HOME` | `/opt/hf-cache` | backend image | Model cache baked at build; keep the default |
| `PORT` | `8000` | backend | Render injects its own; the entrypoint binds to it |
| `RAW_DIR` | `./data/raw` (`/data/raw` in Docker) | backend | |
| `MANIFEST_PATH` | `./data/manifest.json` (`/data/manifest.json`) | backend | Entrypoint checks this file |
| `CHROMA_PATH` | `./data/chroma` (`/data/chroma`) | backend | Must be persistent; the entrypoint checks this dir |
| `CHROMA_COLLECTION` | `mf_faq_chunks` | backend | |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | backend | JSON array, not comma-separated |
| `RATE_LIMIT_PER_MIN` | `10` | backend | `0` disables |
| `LOG_LEVEL` | `INFO` | backend | JSON logs |
| `RUN_INGEST` | `auto` | backend container | `auto`, `always`, `never` |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | frontend **build** | Inlined by Next.js; rebuild to change |

The backend image already sets the `/data` paths; compose and `render.yaml`
repeat them explicitly so the configuration is visible.

---

## 5. Verification

### 5.1 Health and chat

```powershell
Invoke-RestMethod https://YOUR-API/api/health | ConvertTo-Json
# {"status":"ok","chunks":47,"embedding_model_loaded":true,
#  "llm_configured":true,"last_ingest_at":"..."}

$body = @{ message = "What is the expense ratio of HDFC Flexi Cap Fund?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri https://YOUR-API/api/chat `
  -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 4
```

### 5.2 CORS preflight

```powershell
$headers = @{
  Origin = "https://your-frontend.vercel.app"
  "Access-Control-Request-Method" = "POST"
  "Access-Control-Request-Headers" = "content-type"
}
$r = Invoke-WebRequest -Method Options -Uri https://YOUR-API/api/chat -Headers $headers
$r.Headers["Access-Control-Allow-Origin"]
```

The value must equal the frontend origin. A mismatch shows up in the browser
console as a CORS error before the request is sent.

### 5.3 Rate limit

With `RATE_LIMIT_PER_MIN=3`, the fourth chat request inside a minute returns
`429` with a `Retry-After` header:

```powershell
1..4 | ForEach-Object {
  try {
    Invoke-WebRequest -Method Post -Uri https://YOUR-API/api/chat `
      -ContentType "application/json" `
      -Body (@{ message = "Should I buy HDFC Mid Cap Fund?" } | ConvertTo-Json) |
      Select-Object -ExpandProperty StatusCode
  } catch {
    Write-Output $_.Exception.Response.StatusCode.value__
  }
}
# 200 200 200 429
```

Health probes (`GET /api/health`) are never limited. In the UI a 429 appears as
a "Too many requests" bubble with the normal Retry button, using the response's
`Retry-After` value (CORS exposes that header to the browser). The limiter is
in-process and per client IP (`X-Forwarded-For` aware); with multiple
workers/replicas the effective limit multiplies. Use Redis if you need a strict
global limit.

### 5.4 Persistence

```powershell
docker compose restart backend
docker compose exec backend sh -c 'ls -la /data /data/chroma'
Invoke-RestMethod http://localhost:8000/api/health | ConvertTo-Json
```

`chunks` must stay `47` and the entrypoint must log `Using existing corpus`.
`python -m scripts.ingest --rebuild` is idempotent and can be re-run to refresh
Groww data without touching configuration.

### 5.5 No secrets in the image or bundle

```powershell
# backend image: no key baked into layers
docker history hdfc-mf-faq-backend --no-trunc | Select-String "gsk_"

# frontend bundle: only the public API base URL
findstr /s /m "gsk_" frontend\.next\*
findstr /s /m "GROQ_API_KEY" frontend\src\*
```

All three commands must print nothing.

---

## 6. Operational notes

| Topic | Detail |
|---|---|
| Cold start | The model is in the image; Render may still take ~30–60 s to boot the container. |
| Corpus refresh | `RUN_INGEST=always` rebuilds on every start; otherwise run the ingest command inside the service. |
| Groq limits | Free-tier keys rate-limit at roughly 30 requests/min; the UI surfaces 503 with Retry. |
| Data | `/data` holds raw pages, manifest, and Chroma. Losing it only costs one rebuild. |
| Auth | None. This is a demo; put it behind a private URL if that matters. |
| Scale | Single process by design: Chroma embedded, rate limiter in memory. Horizontal scaling needs a shared limiter and an external vector store. |
| Logging | JSON lines on stdout; message text and PII are never logged. |
| Cost | One small web service + one free Vercel project. Groq usage is per question. |

---

## 7. Definition of Done

- [x] Backend and frontend Dockerfiles, entrypoint, `.dockerignore`.
- [x] `docker-compose.yml` with health checks and a persistent `mf_data` volume.
- [x] `render.yaml` blueprint with secret env var and `/data` disk.
- [x] Rate limit implemented and tested (`RATE_LIMIT_PER_MIN`, 429 + `Retry-After`); the UI shows a specific 429 message.
- [x] CORS origins configurable as JSON; preflight verified locally.
- [x] Health check used by Compose, Render, and the image itself.
- [x] Secrets stay in `backend/.env` / host dashboards; bundle scan clean.
- [x] Persistence verified by restarting the backend process against existing data.
- [ ] Public URL deployed (requires a host account; optional).
