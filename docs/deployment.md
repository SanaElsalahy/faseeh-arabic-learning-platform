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
docker build -t faseeh-web frontend
docker run -p 8080:8080 -e BACKEND_URL=http://host.docker.internal:8000 faseeh-web
```

## Zeabur (investigation summary)

Based on Zeabur's documentation (Python guide, Dockerfile guide, prebuilt-service guide):

| Concern | Finding | Faseeh setup |
|---|---|---|
| FastAPI | supported; a root `Dockerfile` is auto-detected and used | backend service from repo root |
| Frontend | separate service; set *Root Directory* to `frontend` (Dockerfile there) | static nginx image |
| Python version | default 3.10 unless declared; `zbpack.json` `python.version` | `zbpack.json` sets 3.12 (used only if the Dockerfile is ignored) |
| Env vars | set per service in the dashboard; `${VAR}` references | `GEMINI_API_KEY`, `LLM_PROVIDER`, `DEFAULT_MODEL`, `GEMINI_FALLBACK_MODELS`, `WHISPER_*`, `LEARNER_DB_PATH=/data/faseeh_learners.sqlite3` |
| Frontend API URL | Vite variables are build-time | keep `VITE_API_BASE_URL=/api` (default); set runtime `BACKEND_URL` on the frontend service |
| Persistence | services are stateless; add a **volume** (billed storage) | mount at `/data` (DB + `HF_HOME` model cache) |
| Uploads | multipart through the HTTP port | audio ≤ 15 MB, never stored |
| CORS | backend allows local Vite origins + `CORS_ORIGINS` (with credentials) | production uses the same-origin `/api` proxy (Stage 2 section below); set `CORS_ORIGINS=<frontend URL>` as well |
| Resources | Whisper `small` int8 needs ~1 GB RAM and a CPU core per request (~3.5 s per 4 s clip) | choose a plan with ≥ 2 GB RAM, or set `WHISPER_MODEL=base` |
| Secrets | server-side only; the frontend never sees the Gemini key | ✓ |

## Remaining steps for the owner

1. Create a Zeabur project; add a service from the GitHub repo (backend, root directory `/`).
2. Add a volume mounted at `/data`; set the environment variables above.
3. Add a second service with root directory `frontend` and set `BACKEND_URL` to the backend's
   private address (see the Stage 2 section below).
4. Set the backend variables in the Stage 2 table below (`DEVELOPER_KEY`, `DEVELOPER_USERNAMES`,
   `TRUST_PROXY_HEADERS`, `CORS_ORIGINS`) and redeploy.
5. Verify `/health`, `/system/status`, a placement start, and a speaking submission.

## Stage 2: accounts and same-origin API (2026-11-27)

Sign-in uses HttpOnly cookies, so **the browser must reach the API on the same origin as the app**.
The frontend image now does this itself: nginx serves the app and forwards `/api/...` to the
backend (`frontend/nginx.conf.template`). The frontend is built with `VITE_API_BASE_URL=/api` (the
default).

```
browser ──https──▶ frontend service (nginx)  ── /         → React app
                                             └─ /api/...  → BACKEND_URL (FastAPI, private)
```

### Zeabur setup (what to configure by hand)

| Service | Setting | Value |
|---|---|---|
| backend (repo root) | volume | mount at `/data` (database, backups, Whisper cache) |
| backend | `LEARNER_DB_PATH` | `/data/faseeh_learners.sqlite3` (already the image default) |
| backend | `DEVELOPER_KEY` | a new key, at least 32 characters (`openssl rand -base64 48`). Add it as a secret variable on the **backend service only** |
| backend | `DEVELOPER_USERNAMES` | comma-separated developer usernames |
| backend | `TRUST_PROXY_HEADERS` | `true`, **only** if the backend has no public domain (reachable only from the frontend service). Then rate limiting sees real client addresses |
| backend | `CORS_ORIGINS` | the public frontend URL, e.g. `https://faseeh.zeabur.app` (belt and braces: same-origin requests are allowed anyway) |
| backend | `GEMINI_API_KEY`, `WHISPER_*`, … | as before |
| frontend (root `frontend`) | `BACKEND_URL` | the backend service's **private** address as shown in Zeabur's networking panel (e.g. `http://<backend-service>.zeabur.internal:8000`). No trailing slash |
| frontend | `VITE_API_BASE_URL` | leave unset (defaults to `/api`) |

After deploying:

1. Open the frontend URL, create your account.
2. Open the backend service's terminal in Zeabur and run
   `python -m app.auth.admin grant-developer <username>`, then
   `python -m app.auth.admin check-developer-setup`.
3. Sign in on the Developer tab with username, password and key.
4. Check that `https://<frontend>/api/health` answers `{"status":"ok"}` and
   `https://<frontend>/api/system/status` answers `401` when signed out.

Cookies are `Secure` automatically on any host other than localhost, so the site must be served
over HTTPS (Zeabur domains are). To rotate the key, change `DEVELOPER_KEY` on the backend service
and redeploy; all developer sessions end.

**Streamlit is not deployed.** It is not in `requirements-deploy.txt` or either image, and it
listens on 127.0.0.1 only. The learner product is the React app behind sign-in.

These settings were written from the project's existing Docker/nginx/Zeabur files. They were **not
deployed or built on this machine** (Docker is not installed here).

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
