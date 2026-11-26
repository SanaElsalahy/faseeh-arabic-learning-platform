# Deployment

**Status: prepared, not deployed.** Nothing has been deployed publicly; deploying needs the team's
Zeabur account and approval. The container images below were written for Zeabur but are plain
Docker and were **not built on this machine** (Docker is not installed here).

## Local (development)

See the README: `uvicorn app.main:app` (backend), `npm run dev` (frontend), `streamlit run …`.

## Containers

| Image | File | Contents |
|---|---|---|
| Backend | `Dockerfile` (repo root) | Python 3.12-slim, ffmpeg, `requirements-deploy.txt` (no camel-tools/torch, no streamlit), uvicorn on `$PORT` (default 8000), volume `/data` for the SQLite DB and the Whisper model cache |
| Frontend | `frontend/Dockerfile` | Node 22 build → nginx serving `dist/` on `$PORT` (8080), SPA fallback |

```powershell
docker build -t faseeh-api .
docker run -p 8000:8000 --env-file .env -v faseeh-data:/data faseeh-api
docker build -t faseeh-web --build-arg VITE_API_BASE_URL=http://localhost:8000 frontend
docker run -p 8080:8080 faseeh-web
```

## Zeabur (investigation summary)

Based on Zeabur's documentation (Python guide, Dockerfile guide, prebuilt-service guide):

| Concern | Finding | Faseeh setup |
|---|---|---|
| FastAPI | supported; a root `Dockerfile` is auto-detected and used | backend service from repo root |
| Frontend | separate service; set *Root Directory* to `frontend` (Dockerfile there) | static nginx image |
| Python version | default 3.10 unless declared; `zbpack.json` `python.version` | `zbpack.json` sets 3.12 (used only if the Dockerfile is ignored) |
| Env vars | set per service in the dashboard; `${VAR}` references | `GEMINI_API_KEY`, `LLM_PROVIDER`, `DEFAULT_MODEL`, `GEMINI_FALLBACK_MODELS`, `WHISPER_*`, `LEARNER_DB_PATH=/data/faseeh_learners.sqlite3` |
| Frontend API URL | Vite variables are build-time | build arg `VITE_API_BASE_URL=<backend URL>` |
| Persistence | services are stateless; add a **volume** (billed storage) | mount at `/data` (DB + `HF_HOME` model cache) |
| Uploads | multipart through the HTTP port | audio ≤ 15 MB, never stored |
| CORS | backend allows local Vite origins + `CORS_ORIGINS` | set `CORS_ORIGINS=<frontend URL>` on the backend service |
| Resources | Whisper `small` int8 needs ~1 GB RAM and a CPU core per request (~3.5 s per 4 s clip) | choose a plan with ≥ 2 GB RAM, or set `WHISPER_MODEL=base` |
| Secrets | server-side only; the frontend never sees the Gemini key | ✓ |

## Remaining steps for the owner

1. Create a Zeabur project; add a service from the GitHub repo (backend, root directory `/`).
2. Add a volume mounted at `/data`; set the environment variables above.
3. Add a second service with root directory `frontend`, build argument `VITE_API_BASE_URL`.
4. Set `CORS_ORIGINS` on the backend to the frontend URL and redeploy.
5. Verify `/health`, `/system/status`, a placement start, and a speaking submission.

## Stage 1 notes (2026-11-26)

- The frontend defaults to calling the API at `/api` on its own origin. When the frontend and
  backend are separate Zeabur services, either build with `VITE_API_BASE_URL=<backend URL>` (works
  for Stage 1, which has no cookies) or add an nginx `location /api/ { proxy_pass <backend>/; }`.
  **Stage 2 sign-in cookies require the same-origin `/api` setup.** See
  [stage-2-plan.md](stage-2-plan.md#3-frontend-integration-points-already-prepared-in-stage-1).
- Streamlit is a local development tool and is not deployed (it is not in `requirements-deploy.txt`
  and listens on 127.0.0.1 only).
- `DEVELOPER_KEY` and `DEVELOPER_USERNAMES` are reserved for Stage 2 and belong only in the
  backend service's environment, never in frontend build variables.
