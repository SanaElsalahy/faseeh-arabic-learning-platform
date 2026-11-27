# Faseeh — Remaining Work

Only work that is **not** done. Complexity: S (hours), M (1–2 days), L (a week+).

## Must complete before the final demonstration

| Task | Why | What to do | Priority | Depends on | Size | Required |
|---|---|---|---|---|---|---|
| Review and merge the audit branch | The fixes are on branch `audit/final-review` | Read the diff, run tests, open a PR into `feature/reading-agent` | P0 | Team agreement | S | Yes |
| Restart backend after merging | New content (885 records) and code are loaded at start-up; the pronunciation model downloads on the first spoken answer (~1.3 GB) | Stop and start `uvicorn`; record one read-aloud answer once before the demo | P0 | Merge | S | Yes |
| Run a pilot with real learners | Levels and pronunciation feedback are validated on corpus/native data only | `docs/pilot-testing.md`; afterwards `python -m app.content.level_review learners` and re-import | P1 | A few testers | M | Recommended |
| Demo script and test accounts | A smooth, honest demo | Create a fresh learner; rehearse placement → one item per skill → progress; prepare a working Gemini key and a fallback answer ("held for review") if Gemini is down | P0 | — | S | Yes |
| Microphone check on the demo machine | Speaking needs it | Open Speaking, record, confirm the transcript appears | P0 | — | S | Yes |

## Recommended before final submission

| Task | Why | What to do | Priority | Depends on | Size | Required |
|---|---|---|---|---|---|---|
| Teacher review of team drafts | 107 team items (grammar, scenarios, passages, prompts) are labelled drafts; they were reviewed by Gemini, not yet by a teacher | An Arabic teacher checks wording and vowels; mark approved | P1 | Teacher | M | Recommended |
| Python dependency audit | Not run in this audit | `pip install pip-audit; pip-audit -r requirements.txt` and update flagged packages | P1 | — | S | Recommended |
| Verified deployment | Evaluators may want a URL | Follow `FASEEH_FINAL_HANDOVER.md` §11 on Zeabur; record the URL and checks | P1 | Team authorisation, Zeabur account | M | Optional |
| Remove dormant TTS code | No learner feature uses it | Delete `/speech/tts`, `app/speech/tts.py` usage in Streamlit, `TtsButton` | P2 | Teammates agree | S | Optional |
| More C2 reading and writing | After the independent level review C2 has 9 reading and 7 writing items | Add team-written C2 texts and prompts | P2 | Teacher | M | Optional |
| Mirror the level ring in Arabic | Cosmetic | Reverse arc direction under `dir="rtl"` | P2 | — | S | Optional |
| Parallel rubric + second opinion | Free writing takes ~16 s | Start the second opinion while the rubric runs | P2 | — | M | Optional |
| Remove the odd Tatoeba A1 sentence «القمر الحلم من الشمس» | Unnatural item | Add to a review/skip list in the importer | P2 | — | S | Optional |

## Future improvements (beyond the capstone)

| Task | Why | What to do | Size |
|---|---|---|---|
| Prosody and scenario pronunciation | Read-aloud sounds are scored; stress, rhythm, intonation and free speech are not | Prosody models; phoneme checks on the recognised transcript of free speech | L |
| IRT-calibrated adaptive test | The pilot calibration moves items one level at a time | With enough responses, fit an IRT model and replace the staircase with a proper CAT | L |
| Alphabet and sound track for absolute beginners | Kaleela/AlifBee start there | Letters, shapes and sounds with human audio | L |
| Spaced-repetition model fitted to data | BKT/interval doubling are uncalibrated | Half-life regression once enough review data exists | L |
| Recording page for trusted speakers | Human audio is the bottleneck | Let approved teachers record missing items in the app | M |
