# HDFC Mutual Fund FAQ — Frontend

Next.js 16 (App Router) chat client for the facts-only FAQ assistant. The UI is a
thin client: answers, citations, refusals, and the "Last updated" line all come
from the FastAPI backend.

For the full setup (backend, ingestion, evaluation) see the
[repository README](../README.md).

## Run

```powershell
npm install
copy .env.example .env.local
npm run dev
```

Open <http://localhost:3000>. The backend must be running at
`http://localhost:8000`.

`.env.local`:

```dotenv
NEXT_PUBLIC_API_BASE_URL=http://localhost:8000
```

That is the only variable the browser bundle needs. `GROQ_API_KEY` lives in
`backend/.env` and is never exposed here.

## Build

```powershell
npm run build
npm start
```

## Deploy (Vercel)

The frontend is one of two Vercel projects; the API lives in `backend/` as a
container project. Full walkthrough: [`docs/deployment.md`](../docs/deployment.md).

| Setting | Value |
|---|---|
| Root Directory | `frontend` (the repo root has no `package.json`) |
| Framework Preset | Next.js |
| Install Command | `npm ci` |
| Build Command | `npm run build` |
| Output Directory | leave empty (`.next` is detected) |
| Node.js Version | 22.x |
| Environment variable | `NEXT_PUBLIC_API_BASE_URL=https://<api-project>.vercel.app` |

Set the variable for **Production** and **Preview**. `NEXT_PUBLIC_*` values are
inlined at build time, so changing the API URL requires a redeploy, and a missing
value silently falls back to `http://localhost:8000`. Do not add backend secrets
to this project.

## Layout

| Path | Purpose |
|---|---|
| `src/app/page.tsx` | Page shell and header |
| `src/app/layout.tsx` | Metadata (title, description) |
| `src/app/icon.svg` | Favicon |
| `src/components/ChatWindow.tsx` | Message state, history window, send/retry |
| `src/components/EmptyState.tsx` | Welcome line + 3 example questions |
| `src/components/MessageBubble.tsx` | Answer body, citation card, error + Retry |
| `src/components/Composer.tsx` | Bottom-pinned input; Enter sends, Shift+Enter newline |
| `src/components/CitationLink.tsx` | Single allowlisted source card |
| `src/components/TypingIndicator.tsx` | Loading state |
| `src/components/DisclaimerBar.tsx` | Persistent "Facts-only. No investment advice." |
| `src/lib/api.ts` | Typed `POST /api/chat` client; `ApiError` carries status/`Retry-After` |
