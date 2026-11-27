# Faseeh — team update (27 Nov 2026)

Everything is on the `feature/reading-agent` branch.

## What's new

- **Grading by meaning:** "alot" for كثير counts as correct; saving is faster.
- **Placement test:** writing starts with one word, then a sentence, then a paragraph. You can go
  back to earlier questions, and results show only at the end.
- **Pronunciation:** read-aloud answers get a score and tips such as "ح sounded like ه".
- **Speaking:** recording only, with an example answer shown first.
- **Levels:** checked by an independent AI rater; A1 and A2 are really easy now.
- **More content:** 885 items, including new reading, writing, speaking and grammar material.
  Religion, politics and other sensitive topics are filtered out.
- **New look:** simpler Home with four skills. Vocabulary is inside Reading and Grammar inside
  Writing. There's dark mode and better Arabic fonts.
- **Sign-in:** learners use a username and password. Developers use a username and their own key.

## Run it

```powershell
git pull
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
cd frontend; npm install; cd ..
```

Open two terminals:

```powershell
# 1 - backend
.\.venv\Scripts\Activate.ps1
uvicorn app.main:app --reload --host 127.0.0.1 --port 8000

# 2 - app (then open http://127.0.0.1:5173)
cd frontend
npm run dev
```

- If `npm` is not recognised: install Node.js, then close **all** VS Code windows and reopen.
- Your first spoken answer downloads the pronunciation model (about 1.3 GB, once).

## Developer access

Ask Sana for your personal key. Add it to your `.env` as `DEVELOPERS=yourname:yourkey` and
restart the backend. Then sign in on the **Developer** tab with your username and key.

## Test it

```powershell
$env:FASEEH_DEVELOPER_MODE="false"; python -m pytest -q
cd frontend; npm test; npm run build
```

## Share with testers

Run `powershell -ExecutionPolicy Bypass -File scripts\share.ps1` and send the
`https://….trycloudflare.com` link it prints. Details are in `docs/pilot-testing.md`.

## More detail

- `FASEEH_FINAL_AUDIT_REPORT.md`: what was checked and fixed, with test results
- `FASEEH_FINAL_HANDOVER.md`: full setup and troubleshooting
- `FASEEH_REMAINING_WORK.md`: what's left
