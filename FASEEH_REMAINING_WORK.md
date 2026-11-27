# Faseeh — Remaining Work

Only work that is **not** done. Complexity: S (hours), M (1–2 days), L (a week+).

## Must complete before the final demonstration

| Task | Why | What to do | Priority | Depends on | Size | Required |
|---|---|---|---|---|---|---|
| Review and merge the audit branch | The fixes are on local branch `audit/final-review` | Read the diff, run tests, push the branch, open a PR into `feature/reading-agent` | P0 | Team agreement | S | Yes |
| Restart backend after merging | New content (826 records) and code are loaded at start-up | Stop and start `uvicorn` | P0 | Merge | S | Yes |
| Demo script and test accounts | A smooth, honest demo | Create a fresh learner; rehearse placement → one item per skill → progress; prepare a working Gemini key and a fallback answer ("held for review") if Gemini is down | P0 | — | S | Yes |
| Microphone check on the demo machine | Speaking needs it | Open Speaking, record, confirm the transcript appears | P0 | — | S | Yes |

## Recommended before final submission

| Task | Why | What to do | Priority | Depends on | Size | Required |
|---|---|---|---|---|---|---|
| Teacher review of team drafts | 66 team items (grammar, scenarios, examples) are labelled drafts | An Arabic teacher checks wording and vowels; mark approved | P1 | Teacher | M | Recommended |
| Python dependency audit | Not run in this audit | `pip install pip-audit; pip-audit -r requirements.txt` and update flagged packages | P1 | — | S | Recommended |
| Verified deployment | Evaluators may want a URL | Follow `FASEEH_FINAL_HANDOVER.md` §11 on Zeabur; record the URL and checks | P1 | Team authorisation, Zeabur account | M | Optional |
| Remove dormant TTS code | No learner feature uses it | Delete `/speech/tts`, `app/speech/tts.py` usage in Streamlit, `TtsButton` | P2 | Teammates agree | S | Optional |
| More content at thin levels | e.g. 3 grammar topics per level, 12 C1/C2 listening clips | Add licence-cleared human recordings and team items | P2 | Teacher / recordings | M–L | Optional |
| Mirror the level ring in Arabic | Cosmetic | Reverse arc direction under `dir="rtl"` | P2 | — | S | Optional |
| Parallel rubric + second opinion | Free writing takes ~16 s | Start the second opinion while the rubric runs | P2 | — | M | Optional |
| Remove the odd Tatoeba A1 sentence «القمر الحلم من الشمس» | Unnatural item | Add to a review/skip list in the importer | P2 | — | S | Optional |

## Future improvements (beyond the capstone)

| Task | Why | What to do | Size |
|---|---|---|---|
| Pronunciation and fluency assessment | Currently not measured | Forced alignment / phoneme models for Arabic; validate with teachers | L |
| Calibrated item difficulty | Levels are corpus estimates | Collect learner responses; fit an IRT model; replace the staircase with a proper CAT | L |
| Alphabet and sound track for absolute beginners | Kaleela/AlifBee start there | Letters, shapes and sounds with human audio | L |
| Spaced-repetition model fitted to data | BKT/interval doubling are uncalibrated | Half-life regression once enough review data exists | L |
| Recording page for trusted speakers | Human audio is the bottleneck | Let approved teachers record missing items in the app | M |
