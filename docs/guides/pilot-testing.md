# Pilot testing with real learners

Goal: let real learners use Faseeh for a week, collect their feedback, and use their answers to
calibrate item levels (`python -m app.content.level_review learners`).

## Option A — quick pilot from one laptop (free, HTTPS)

The app runs on your laptop; testers open a public HTTPS link (HTTPS is needed for the microphone).
The laptop must stay on and online during the pilot.

1. Once: `winget install --id Cloudflare.cloudflared`
2. Stop any backend/app you already have running (Ctrl+C in those terminals).
3. Run, from the project folder:
   ```powershell
   powershell -ExecutionPolicy Bypass -File scripts\share.ps1
   ```
   It opens two windows (backend and app) and then prints a link like
   `https://random-words.trycloudflare.com`. Send that link to testers.
4. Keep the window open. Ctrl+C stops sharing; close the two other windows to stop the app.
   The link changes every time you run the script.

What the script does (if you prefer three terminals): backend with `TRUST_PROXY_HEADERS=true` on
port 8000; `npm run build` then `vite preview --port 4173` with `FASEEH_ALLOWED_HOSTS=.trycloudflare.com`;
`cloudflared tunnel --url http://127.0.0.1:4173` (full path
`C:\Program Files (x86)\cloudflared\cloudflared.exe` if `cloudflared` is not recognised).

Checked locally (27 Nov 2026): pages load for `*.trycloudflare.com`, unknown host names are refused,
sign-up works with a Secure, HttpOnly cookie, and requests from other sites are refused. Each tester
creates their own account; don't give testers a developer key.

## Option B — hosted pilot on Zeabur (longer pilots, no laptop needed)

Follow `docs/guides/deployment.md` and `docs/guides/setup-and-troubleshooting.md` §11: deploy the backend and frontend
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
