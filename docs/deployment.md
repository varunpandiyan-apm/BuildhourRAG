# Deployment

Phase 9 is optional: the project is complete without a public URL. This guide
covers three ways to share it — **Vercel for both services** (primary), Docker
Compose on one host (local demo), and Render (API) + Vercel (UI) as an
alternative.

> **Environment note:** Docker is not installed on the machine where this project
> was built, so the image files and Compose stack are provided but were **not
> container-built locally**. Everything that could be verified without Docker
> was: the rate limiter, CORS, health checks, persistence across a backend
> restart, and secret hygiene (see [Verification](#6-verification)).

### Live deployment (Vercel)

| Service | URL | Vercel project | Root Directory |
|---|---|---|---|
| Frontend | <https://buildhourrag.vercel.app> | `buildhourrag` | `frontend` |
| Backend | <https://hdfc-mf-faq-api-product-10e6.vercel.app> | `hdfc-mf-faq-api` | `backend` |

Both projects track `main` on GitHub: a push triggers a production deployment.
`NEXT_PUBLIC_API_BASE_URL` on the frontend points at the backend's stable
`*-product-10e6.vercel.app` alias, not at a per-deployment URL.

---

## 1. What runs where

```
Browser
  │
  ▼
Frontend (Next.js)  ──NEXT_PUBLIC_API_BASE_URL──▶  Backend (FastAPI)  ──▶  Groq API
Vercel (Next.js preset)                            Vercel (container preset)
                                                          │
                                                          ├── image: /opt/mf-data   (corpus, baked at build)
                                                          ├── image: /opt/hf-cache  (embedding model, baked)
                                                          └── /tmp/mf-data          (copied at boot, writable)
```

- Two Vercel projects from one repository: `frontend/` (Next.js) and `backend/`
  (Python container). They are independent, so they can be deployed and rolled
  back separately.
- The backend image contains code, the embedding model, **and the 47-chunk
  corpus**. Vercel containers have no persistent disk and a read-only root
  filesystem, so `backend/Dockerfile.vercel` runs the ingest at build time and
  `backend/vercel-start.sh` copies the result into `/tmp` on every boot.
- The frontend is a static/SSR client. It holds no secrets.

The local/Render `backend/Dockerfile` is unchanged: it expects a writable,
persistent `/data` volume. **Vercel must use `backend/Dockerfile.vercel`**, which
Vercel selects automatically because of the `.vercel` suffix.

---

## 2. Option A — Vercel for both services (primary)

### 2.1 Backend project

1. Push the repository to GitHub.
2. Vercel → **Add New → Project** → import the repo.
3. Configure the project:

| Setting | Value |
|---|---|
| Project name | `hdfc-mf-faq-api` |
| **Root Directory** | **`backend`** |
| Framework Preset | **Container** (auto-detected from `Dockerfile.vercel`) |
| Build Command | leave empty |
| Output Directory | leave empty |
| Install Command | leave empty |
| Node.js Version | not used |
| Region | `bom1` (Mumbai) or `sin1` (Singapore) |

4. Add environment variables (Production **and** Preview):

```dotenv
GROQ_API_KEY=gsk_...                 # secret; mark Sensitive
GROQ_MODEL=qwen/qwen3.8-27b
GROQ_TEMPERATURE=0.1
GROQ_MAX_TOKENS=350
CORS_ORIGINS=["https://your-frontend.vercel.app"]
RATE_LIMIT_PER_MIN=10
LOG_LEVEL=INFO
PORT=8000
```

`PORT=8000` is **required**: Vercel routes containers to port 80 by default while
uvicorn listens on 8000, so without it every request is a 502.

Do **not** set `RAW_DIR`, `MANIFEST_PATH`, `CHROMA_PATH`, or `RUN_INGEST` here.
The image and the start script own those paths, and the start script bypasses
`docker-entrypoint.sh` entirely.

5. Deploy. The first build installs PyTorch (CPU), warms the embedding model,
   fetches the five Groww pages, chunks, embeds, and writes Chroma into the
   image — expect several minutes and a ~1–2 GB image. The build **fails** if a
   page cannot be loaded, instead of shipping a partial corpus.
6. Note the URL, for example `https://hdfc-mf-faq-api.vercel.app`.

CLI equivalent:

```powershell
npm i -g vercel
cd backend
vercel link
vercel env add GROQ_API_KEY production       # paste the key
vercel env add CORS_ORIGINS production       # paste the JSON array
vercel env add PORT production               # 8000
vercel --prod
```

The dashboard is easier for the JSON `CORS_ORIGINS` value.

### 2.2 Frontend project

Import the same repository as a **second** Vercel project:

| Setting | Value |
|---|---|
| Project name | `hdfc-mf-faq` |
| **Root Directory** | **`frontend`** — mandatory |
| Framework Preset | **Next.js** |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | leave empty (`.next` is detected) |
| Node.js Version | **22.x** |
| Environment variable | `NEXT_PUBLIC_API_BASE_URL=https://hdfc-mf-faq-api.vercel.app` |

Set the variable for **Production** and **Preview**, with no trailing slash.

Why Root Directory matters: there is no `package.json` at the repository root, so
a default deploy from the root fails.

`NEXT_PUBLIC_*` values are **inlined at build time**. Changing the API URL
requires a redeploy, not a restart. If the variable is missing, the app silently
falls back to `http://localhost:8000`.

Vercel manages the start command (`next start` equivalent); do not set one.

CLI equivalent:

```powershell
cd frontend
vercel link
vercel env add NEXT_PUBLIC_API_BASE_URL production
vercel env add NEXT_PUBLIC_API_BASE_URL preview
vercel --prod
```

### 2.3 Close the CORS loop

After the frontend URL exists, set it on the **backend** project and redeploy:

```dotenv
CORS_ORIGINS=["https://hdfc-mf-faq.vercel.app"]
```

Use the exact origin, including scheme, with no trailing slash. The value is a
JSON array, not a comma-separated list.

For preview deployments, add the stable branch alias:

```dotenv
CORS_ORIGINS=["https://hdfc-mf-faq.vercel.app","https://hdfc-mf-faq-git-main-your-scope.vercel.app"]
```

Vercel preview URLs are unique per deployment; the branch alias is stable.
Starlette does not support `https://*.vercel.app` with credentials, so either
list exact origins or lock the demo to the production domain.

Also check **Settings → Deployment Protection** on the API project: production
must be publicly reachable, or the browser gets a 401 before CORS is evaluated.

### 2.4 Refreshing the corpus

On Vercel the corpus is frozen into the image, because the runtime cannot write a
persistent `/data`. "Last updated from sources" therefore reflects the date the
image was built (the date the pages were fetched), which keeps the line truthful.

To re-fetch the five Groww pages:

1. Change `ARG CORPUS_REFRESH=...` in `backend/Dockerfile.vercel` to today's date
   and push — this busts the ingest layer cache, or
2. redeploy the backend and disable build-cache reuse in the Vercel dialog.

A redeploy without either step reuses the cached ingest layer and serves the same
snapshot.

### 2.5 One-project alternative (Vercel Services)

Vercel can run both services in a single project with `vercel.json` `services`
plus `rewrites` (`/api/*` → backend, everything else → frontend), which removes
CORS and `NEXT_PUBLIC_API_BASE_URL` entirely. The two-project setup above is
documented instead because it keeps the frontend and backend lifecycles separate
and matches the local Compose layout.

---

## 3. Option B — Docker Compose (single host, local demo)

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

## 4. Option C — Render (API) + Vercel (UI)

Use this when you want a writable, persistent corpus volume and a long-running
process. No code changes are required; `render.yaml` is already in the repo.

1. Render → **New → Blueprint** → select the repo. It creates
   `hdfc-mf-faq-api` from `backend/Dockerfile` with a 2 GB disk at `/data` and
   health check `/api/health`.
2. Set `GROQ_API_KEY` in the Render dashboard (the blueprint marks it
   `sync: false`, so it is never stored in the repo).
3. Deploy. First boot ingests into `/data`; later deploys reuse the disk.
4. Deploy the frontend to Vercel exactly as in §2.2, with
   `NEXT_PUBLIC_API_BASE_URL=https://hdfc-mf-faq-api.onrender.com`.
5. Set the backend's `CORS_ORIGINS` to the Vercel origin and redeploy.

Render free instances sleep on idle and do not support disks; the blueprint uses
the `starter` plan for that reason. If you deploy without a disk, set
`RUN_INGEST=always` so every cold start rebuilds the corpus.

---

## 5. Environment variables

| Variable | Default | Where | Notes |
|---|---|---|---|
| `GROQ_API_KEY` | — | backend secret | Never in the frontend or the repo |
| `GROQ_MODEL` | `qwen/qwen3.8-27b` | backend | |
| `GROQ_TEMPERATURE` | `0.1` | backend | |
| `GROQ_MAX_TOKENS` | `350` | backend | |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | backend | Baked into the image |
| `HF_HOME` | `/opt/hf-cache` | backend image | Model cache baked at build |
| `PORT` | `8000` | backend | **Set `8000` on Vercel**; Render injects its own |
| `RAW_DIR` | `./data/raw` | backend | `/opt/mf-data/raw` at build, `/tmp/mf-data/raw` at runtime on Vercel; `/data/raw` on Render |
| `MANIFEST_PATH` | `./data/manifest.json` | backend | Same pattern; the start script checks this file |
| `CHROMA_PATH` | `./data/chroma` | backend | Same pattern; must be writable at runtime |
| `CHROMA_COLLECTION` | `mf_faq_chunks` | backend | |
| `CORS_ORIGINS` | `["http://localhost:3000"]` | backend | JSON array, not comma-separated |
| `RATE_LIMIT_PER_MIN` | `10` | backend | `0` disables |
| `LOG_LEVEL` | `INFO` | backend | JSON logs |
| `RUN_INGEST` | `auto` | Compose/Render only | `auto`, `always`, `never`; unused on Vercel |
| `CORPUS_REFRESH` | `2026-12-02` | `Dockerfile.vercel` build arg | Bump to force a fresh Groww fetch on Vercel |
| `NEXT_PUBLIC_API_BASE_URL` | `http://localhost:8000` | frontend **build** | Inlined by Next.js; redeploy to change |

Compose and `render.yaml` repeat the `/data` paths explicitly so the
configuration is visible. The Vercel image owns its paths; do not override them
in the dashboard.

---

## 6. Verification

### 6.1 Health and chat

```powershell
Invoke-RestMethod https://YOUR-API/api/health | ConvertTo-Json
# {"status":"ok","chunks":47,"embedding_model_loaded":true,
#  "llm_configured":true,"last_ingest_at":"..."}

$body = @{ message = "What is the expense ratio of HDFC Flexi Cap Fund?" } | ConvertTo-Json
Invoke-RestMethod -Method Post -Uri https://YOUR-API/api/chat `
  -ContentType "application/json" -Body $body | ConvertTo-Json -Depth 4
```

The first request after a cold start loads the embedding model from `/tmp`
(~20 s); later requests are ~1–3 s.

### 6.2 CORS preflight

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

### 6.3 Rate limit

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

### 6.4 Persistence

Compose/Render only — the Vercel container has no persistent disk:

```powershell
docker compose restart backend
docker compose exec backend sh -c 'ls -la /data /data/chroma'
Invoke-RestMethod http://localhost:8000/api/health | ConvertTo-Json
```

`chunks` must stay `47` and the entrypoint must log `Using existing corpus`.
`python -m scripts.ingest --rebuild` is idempotent and can be re-run to refresh
Groww data without touching configuration.

### 6.5 No secrets in the image or bundle

```powershell
# backend image: no key baked into layers
docker history hdfc-mf-faq-backend --no-trunc | Select-String "gsk_"

# frontend bundle: only the public API base URL
findstr /s /m "gsk_" frontend\.next\*
findstr /s /m "GROQ_API_KEY" frontend\src\*
```

All three commands must print nothing.

---

## 7. Operational notes

| Topic | Detail |
|---|---|
| Cold start (Vercel) | Idle containers scale to zero after 5 min (30 s in preview). The next request copies ~100 MB to `/tmp` and loads the model: ~20 s on Hobby. Warm the API before a demo. |
| Corpus refresh (Vercel) | Frozen into the image; bump `CORPUS_REFRESH` or redeploy without build cache. |
| Corpus refresh (Compose/Render) | `RUN_INGEST=always` rebuilds on every start; otherwise re-run the ingest command inside the service. |
| Vercel build | First build installs PyTorch and fetches Groww at build time; it needs network access to groww.in. A blocked fetch fails the build by design. |
| Memory (Vercel) | Hobby gives 2 GB / 1 vCPU; torch + MiniLM + Chroma normally fit. Move to Pro (4 GB) if the function OOMs. |
| Rate limiting | Per process. Vercel autoscaling multiplies the effective limit; the UI messages stay correct per user. |
| Groq limits | Free-tier keys rate-limit at roughly 30 requests/min; the UI surfaces 503 with Retry. |
| Auth | None. This is a demo; put it behind a private URL or Deployment Protection if that matters — but keep the API public for the browser. |
| Scale | Single process by design: embedded Chroma, in-memory limiter. Horizontal scale-out needs a shared limiter and an external vector store. |
| Logging | JSON lines on stdout; message text and PII are never logged. |
| Cost | Two Vercel projects; the API is billed per active CPU time and may cold-start. Groq usage is per question. |

---

## 8. Definition of Done

- [x] Backend images for both models: `backend/Dockerfile` (Compose/Render, `/data` volume) and `backend/Dockerfile.vercel` (baked corpus, `/tmp` staging).
- [x] `backend/vercel-start.sh` stages the corpus/model into `/tmp` and binds `$PORT`.
- [x] `docker-compose.yml` with health checks and a persistent `mf_data` volume.
- [x] `render.yaml` blueprint with secret env var and `/data` disk.
- [x] Vercel project settings documented for both projects (root dirs, commands, Node, `PORT`).
- [x] Rate limit implemented and tested (`RATE_LIMIT_PER_MIN`, 429 + `Retry-After`); the UI shows a specific 429 message.
- [x] CORS origins configurable as JSON; preflight verified locally.
- [x] Health check used by Compose, Render, and the image itself.
- [x] Secrets stay in `backend/.env` / host dashboards; bundle scan clean.
- [x] Persistence verified by restarting the backend process against existing data (Compose/Render path).
- [ ] Public URL deployed (requires a host account; optional).
- [ ] Container build verified on a machine with Docker (blocked here).
