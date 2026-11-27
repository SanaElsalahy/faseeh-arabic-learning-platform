# Pilot testing with real learners

Goal: let real learners use Faseeh for a week, collect their feedback, and use their answers to
calibrate item levels (`python -m app.content.level_review learners`).

## Option A — quick pilot from one laptop (free, HTTPS, ~10 minutes)

The app keeps running on your laptop; testers open a public HTTPS link. HTTPS is required for the
microphone (speaking). The laptop must stay on and online during the pilot.

1. Install Cloudflare's tunnel tool once: `winget install --id Cloudflare.cloudflared`
   (reopen VS Code afterwards).
2. Terminal 1 — backend that trusts the tunnel's forwarded headers:
   ```powershell
   .\.venv\Scripts\Activate.ps1
   $env:TRUST_PROXY_HEADERS="true"
   uvicorn app.main:app --host 127.0.0.1 --port 8000
   ```
3. Terminal 2 — production build of the learner app, allowing tunnel host names:
   ```powershell
   cd frontend
   npm run build
   $env:FASEEH_ALLOWED_HOSTS=".trycloudflare.com"
   npx vite preview --port 4173
   ```
4. Terminal 3 — the tunnel:
   ```powershell
   cloudflared tunnel --url http://127.0.0.1:4173
   ```
   It prints a link like `https://random-words.trycloudflare.com`. Send that link to testers.
   The link changes every time you restart the tunnel.

Checked locally (27 Nov 2026): pages load for `*.trycloudflare.com`, unknown host names are refused,
sign-up works with a Secure, HttpOnly cookie, and requests from other sites are refused.

Notes: the backend stays bound to 127.0.0.1 (only the tunnel reaches it). Each tester creates their
own account; progress is separate. Stop the pilot by closing terminal 3. Don't share the developer
key or make testers developers.

## Option B — hosted pilot on Zeabur (longer pilots, no laptop needed)

Follow `docs/deployment.md` and `FASEEH_FINAL_HANDOVER.md` §11: deploy the backend and frontend
images, set `GEMINI_API_KEY`, `DEVELOPER_KEY`, `DEVELOPER_USERNAMES`, `ALLOWED_ORIGINS=<public URL>`,
`TRUST_PROXY_HEADERS=true`, and mount a persistent volume for `var/` (the database). The backend
needs about 2.5 GB of RAM with speech recognition and the pronunciation model
(`PRONUNCIATION_ENABLED=false` saves ~1.3 GB if needed). Note: `requirements-deploy.txt` leaves out
torch/transformers to keep the image small, so a deployed server reports pronunciation as "not measured"
unless you add `torch` and `transformers` to it. Requires the team's Zeabur account.

## What to tell testers (copy and adapt)

> Hi! We're testing Faseeh, an app for learning Modern Standard Arabic. Open <link>, create an
> account with any username (no email needed), take the placement test (~15 min), then practise
> each skill a few times over the week. Speaking needs a microphone. Your answers are stored to
> improve the app; written answers may be checked by Google's Gemini AI; recordings are not stored.
> Please send us feedback: what was confusing, too easy, too hard, or wrong.

Collect feedback with a short form (e.g. Google Forms): level felt right? (too easy / right / too hard
per skill), one thing that confused you, one thing you liked, any wrong answer or Arabic mistake
(with a screenshot).

## After the pilot

```powershell
python -m app.content.level_review learners     # item statistics from real answers -> manifests/learner_calibration.json
python -m app.data.importers.cli import         # apply the calibrated levels
```

Items move one level only when at least 8 placed learners answered them and the evidence is clear
(fewer than 40 % right among learners at or above the item's level → harder; 85 %+ right among
learners one level below → easier).
