# Faseeh — Final Audit Report

**Date:** 27 November 2026 · **Branch audited:** `feature/reading-agent` (after Arwa's Stage 1 and
Ethar's Stage 2 commits) · **Fixes on branch:** `audit/final-review` (local, not pushed)

This is an independent review of the repository as it actually is. Every claim below was checked
against the code or by running it; where something could not be run, it says so.

---

## 1. Overall assessment

Faseeh is a **working, coherent prototype** of an AI-assisted Modern Standard Arabic course. A
learner can create an account, take an adaptive placement test, practise the four skills with
approved content, get feedback that a second component (the Critic) checks before it counts, and
come back later to the same progress. The multi-agent design is real: a compiled LangGraph graph
routes every request, the agents only talk through the graph state, and the Critic can reject an
assessment or send it back for one more try.

The audit found and fixed **two P0-level problems and eleven P1 problems** in the learner journey
(section 5). The most serious were: a correct answer in other words ("alot" for كثير) being marked
wrong, saving taking 15–45 seconds when Gemini was busy, empty submissions and silent recordings
lowering mastery, and a placement retake finished early wiping the learner's levels.

**Ready for demonstration:** yes, with the limits in section 12 stated openly (no pronunciation
scoring, estimated CEFR levels, a small content bank at some levels, Gemini needed for free writing).

---

## 2. What was inspected

| Area | Files / evidence |
|---|---|
| Orchestration | `app/agents/graph.py` (StateGraph, 11 nodes, conditional edges, Critic loop), `app/agents/supervisor.py` |
| Agents | Reading, Writing, Listening, Speaking, Vocabulary, Grammar (`app/agents/*_agent.py`), `content_agent.py` base |
| Critic, learner model | `app/services/critic.py`, `app/agents/progress_agent.py`, `app/services/learner_model.py`, `shared_memory.py` |
| Placement | `app/placement/engine.py`, `docs/architecture/placement-test.md` |
| API, auth, database | `app/main.py` + `app/api/` (38 routes), `app/auth/`, `app/api/`, `app/database/` (SQLite, migrations v1–v4) |
| Gemini, speech | `app/integrations/gemini_client.py`, `llm.py`, `app/speech/` (faster-whisper) |
| Arabic NLP | `app/services/arabic_text.py`, `arabic_nlp.py` (CAMeL Tools), `arabic_input.py`, `app/content/topic_filter.py` |
| Content and importers | `app/data/importers/*`, `app/data/learning_content/` (processed, manifests, quarantine) |
| Frontends | React (`frontend/src`), Streamlit (`app/demo/`) |
| Tests and evaluation | `tests/` (746 tests), `frontend/tests` (36), `app/evaluation/` |
| Docs | README, `docs/*.md`, previous handover and report |

---

## 3. Comparison with similar systems

Sources are listed at the end of this section.

| Area | What comparable products do | Faseeh | Gap / decision |
|---|---|---|---|
| Placement | Duolingo English Test: computerized adaptive test, ML-estimated item difficulty, validated against TOEFL/IELTS (r ≈ 0.73). Babbel: short, light placement. | Adaptive staircase per skill, separate estimates, confidence, writing ladder, can go back to questions. | Faseeh's is closer to a real adaptive test than Babbel's but **not validated**; it is labelled an estimate. Item difficulty comes from corpus statistics, not calibration. Kept honest rather than over-claiming. |
| Personalisation | Duolingo: half-life regression predicts when each word is forgotten; review scheduled per word. | Bayesian Knowledge Tracing per skill, spaced review of words (interval doubling), recurring-mistake tracking, recommendations with reasons. | Simpler than HLR but explainable and visible to the learner. HLR would need much more learner data than a capstone has. |
| Skills | Kaleela: MSA, five skills incl. culture. AlifBee: letters → words → sentences. Busuu: CEFR A1–B2 courses. | Four primary skills A1–C2; vocabulary and grammar inside Reading and Writing. | No alphabet track for absolute beginners (see remaining work). |
| Writing feedback | Busuu: native speakers correct writing (minutes to days). | LLM rubric with grounded corrections, checked by an independent second opinion and the Critic, ~16 s. | Faster than community feedback; accuracy is not native-speaker certified. |
| Speaking | Babbel: speech recognition with pronunciation feedback (reviewers disagree on usefulness). Memrise: native-speaker videos. | Whisper transcription, word accuracy, scenario rubric; **no pronunciation scoring**, stated in the UI. | Pronunciation scoring deferred; claiming it from a transcript would be misleading. |
| Listening | Memrise values native-speaker media over synthetic audio. | Human recordings only (146 → 138 clips after quality fixes); transcript hidden until answered. | Matches the team's rule: no synthetic voices. |
| Feedback | Duolingo/Babbel: immediate right/wrong, short tips. | Right/wrong plus correction, explanation and, for free text, rubric scores; meaning-based acceptance. | Placement deliberately shows results only at the end. |
| Progress | Streaks, XP, leagues (Duolingo). | Per-skill CEFR levels, mastery, history, a level ring on Home. | Gamification left out on purpose: academic tone, and it adds little learning value in a capstone. |

**What Faseeh does differently:** every AI judgement is reviewed by a second component before it
can change progress; every content item carries its source and licence; skill levels are kept
separate instead of one global level.

**Sources**
- Settles, LaFlair, Hagiwara (2020), *Machine Learning–Driven Language Assessment*, TACL — <https://aclanthology.org/2020.tacl-1.17>
- Duolingo English Test as a computerized adaptive test (NeurIPS 2024) — <https://neurips.cc/virtual/2024/107597>
- Settles & Meeder (2016), half-life regression; Duolingo blog — <https://blog.duolingo.com/how-we-learn-how-you-learn>
- Busuu courses (CEFR) — <https://www.busuu.com/en/it-works/courses>; community corrections — <https://www.busuu.com/en/how-to/corrections>
- Kaleela (App Store) — <https://apps.apple.com/us/app/-/id1479694656>; AlifBee — <https://apps.apple.com/us/app/-/id1445883041>
- Babbel method — <https://www.babbel.com/the-babbel-method>; Babbel vs Memrise review — <https://www.alllanguageresources.com/babbel-vs-memrise/>

---

## 4. Implementation status before the audit

| Component | Status found | Notes |
|---|---|---|
| LangGraph Supervisor | Working | Real graph, checkpoints, error routing, bounded Critic loop |
| Six agents | Working | Shared base class; agents never call each other |
| Critic | Working, too rigid | Re-checked keyed answers by string only, so it overruled valid answers in other words |
| Progress agent / learner model | Working, two bugs | Empty answers lowered mastery; empty retake reset levels |
| Placement | Working, weak start for writing | Writing began with a 25–50-word paragraph; per-question right/wrong shown during the test; no way back |
| Content | Working, level and topic issues | Tatoeba "A1" items like "What haunts this forest?"; a few sensitive sentences; technical fragments as A2 listening |
| Gemini client | Working, slow when busy | Timeouts and 504s retried on the same overloaded model with backoff; default (slow) thinking |
| Speech | Working | Honest about not measuring pronunciation; typed "transcript" box let learners paste the target |
| React app | Working, cluttered | Six skill cards; browser text-to-speech (synthetic, often failed); no dark mode; Arabic fell back to a default Windows font |
| Streamlit | Working | Local tool; developer pages behind `FASEEH_DEVELOPER_MODE` |
| Accounts, isolation, monitoring | Working | Verified: other learners' data → 403, signed out → 401 |
| Docs | Partly outdated | Old repo URL, "awaiting approval", browser TTS, old record counts |

---

## 5. Issues found and fixed

Priority: **P0** critical, **P1** important, **P2** improvement. "Verified" = automated test
and/or live run listed in section 9.

| # | P | Issue | Why it matters | Root cause | Fix | Verified |
|---|---|---|---|---|---|---|
| 1 | P0 | "alot" for كثير ("many, much") marked wrong | Learners are told they are wrong when they are right | Keyed answers compared as strings; Critic recomputed the same string match and overruled anything else | New AI meaning check (`app/services/answer_judge.py`) after the key match fails, used by keyed agents and the reading agent; the Critic accepts a non-matching answer only when the cached meaning verdict confirms it | Live: "alot", "lots" correct, "beautiful" wrong, Critic approved; `tests/test_meaning_and_writing.py` |
| 2 | P0 | Saving took 15–45 s ("Saving your answer… 18s") | The core loop felt broken | Gemini timeouts/504 were retried on the same overloaded model with backoff; default thinking level; 25 s request timeout | Timeouts, 504 and 503 switch to the next model at once; `thinking_level=low` (models that reject it are retried without); 10 s request timeout | Live: grading call 0.6–1.5 s on the fallback model; writing rubric + second opinion 16 s |
| 3 | P1 | Empty submission counted as a wrong answer and lowered mastery | Progress that does not reflect ability | API accepted empty answers; progress agent treated "no answer" as evidence | API returns 422 `empty_answer`; "no answer"/"no speech" results never change mastery or the completed count; benchmark policy updated | Scenario G; `tests/test_api.py`, `test_database.py` |
| 4 | P1 | Finishing a placement retake early (no answers) reset all levels to A1 | Data loss for returning learners | A report with no estimates was applied with an "A1" fallback | Empty reports change nothing; on a retake, skills the new report did not assess keep their mastery | Scenario H; two new tests in `tests/test_placement.py` |
| 5 | P1 | Writing placement started with a 25–50-word text | Beginners fail immediately; estimate meaningless | Two free-writing items only | Writing ladder: word → sentence → couple of sentences → paragraph → long text, stops at the first miss | Scenario A; `test_writing_climbs_from_a_word_to_sentences`, `test_writing_stops_at_the_first_missed_step` |
| 6 | P1 | Placement showed right/wrong after each question, no way back | Requested by the team; feedback mid-test biases the learner | `last` feedback in each response | Results only in the final report; question strip to reopen earlier/skipped items; re-answer re-assessed by agent + Critic | `test_learner_can_go_back_and_change_an_answer`; browser screenshots |
| 7 | P1 | A1/A2 reading and writing too hard | Wrong difficulty for beginners | Tatoeba level = average of length and word bands, so short sentences with rare words became A1 | Strict band (the harder of the two); "Tatoeba" self-references removed; new A1–A2 "write the word" task from approved vocabulary (54 items) | A1 sentences now e.g. «أنا طالب جديد», «العالم جميل» |
| 8 | P1 | Sensitive sentences (e.g. «هو مثليّ», wine-glass gloss) | Inappropriate for the course | Topic filter covered religion and politics only | "sensitive" category (sexuality, alcohol, drugs, violence) with article-only prefix stripping after false positives (كبيرة→بيرة, "drunk" as past participle) | `test_sensitive_topics` |
| 9 | P1 | A2 listening clips were technical fragments ("dual- and quad-core processors") | Level label not trustworthy | Speech-corpus clips levelled by length | No A2 from the Arabic Speech Corpus (A2 keeps 30 clips from Common Voice and Nahw.ai) | Import: listening 138, all human |
| 10 | P1 | Speaking: learners could type/paste the target sentence | Score did not reflect speaking | Typed "what you said" box | Recording only; instructions updated | Screenshot; Scenario E (real recording, WER 0) |
| 11 | P1 | No example before a speaking scenario | Learners did not know what to say | Records had no model answer | 12 vowelled MSA example answers, shown before recording | Import: 12/12 scenarios with example |
| 12 | P1 | "Hear the text" used synthetic browser voices | Team rule: no synthetic voices; often failed on Windows | Web Speech API button | Removed from the React app | Code review; screenshots |
| 13 | P1 | Ambiguous multiple choice (بينما: "while" vs "interval, a while") | Two right answers | Wrong options shared a meaning word with the answer | `clearly_different()` for vocabulary and word-meaning distractors | `test_wrong_options_do_not_share_a_meaning_word_with_the_answer` |
| 14 | P2 | Home cluttered (6 skills + suggestion list), meaningless «العربية» circle | Navigation unclear | Vocabulary/grammar as separate paths | Four skill cards; vocabulary under Reading, grammar under Writing (tabs); level ring A1→C2 | Screenshots (light, dark, Arabic) |
| 15 | P2 | No dark mode | Requested | Hard-coded colours (268) | All colours as variables with generated dark values; toggle in the top bar; Settings → Appearance (light/dark/device) | Screenshots |
| 16 | P2 | Arabic text in a default Windows font; no space in "Readingالقراءة" | Readability | `Geeza Pro` (macOS only); margin on the wrong side of an RTL span | Noto Naskh Arabic (content), IBM Plex Sans Arabic (UI), Amiri (headings); flex gap | Screenshots |
| 17 | P2 | Grammar lesson too dense | Hard to read | Every lesson field shown at once | Rule + 3 examples first, the rest folded | Screenshot |
| 18 | P2 | Placement result cluttered | Hard to read | Method text shown to learners | Overall level + four skill levels; method behind "How this was calculated" | Screenshot |
| 19 | P2 | Recommendation reasons showed internal tags ("Repeated 'listening_comprehension' errors") | Learner-facing jargon | Raw tags/ids in text | Plain sentences; grammar topic titles | Code + tests |
| 20 | P2 | Footer "Faseeh · Modern Standard Arabic" | Requested change | — | "With Faseeh, Arabic is easier than you think" (English + Arabic) | Screenshot |
| 21 | P2 | Docs out of date | Misleads evaluators | Not updated after changes | README, architecture, placement, speech, data-review docs updated; this report and three new docs | Review |

---

## 6. Issues not fixed (and why)

| Issue | Why not fixed now | Recommendation |
|---|---|---|
| Pronunciation of scenarios (free speech) and prosody | Phoneme comparison needs a known target text; stress/intonation need a different model | Read-aloud pronunciation is now scored (section 13); scenarios stay word-based |
| CEFR levels not yet calibrated on real learners | Needs the pilot's answers | Calibration tool and pilot guide added (section 13); run after the pilot |
| Streamlit duplicates part of the React app | It is the team's local testing tool; removing it would lose working features | Keep as developer tool (stated in README) |
| Dormant TTS code (`/speech/tts`, Streamlit `browser_voice`) | No learner item uses it; removing it touches teammates' files | Remove after the demo |
| `pip-audit` not run | Not installed; adding tools was out of scope | Run `pip install pip-audit; pip-audit` before submission |
| One Tatoeba A1 sentence is odd («القمر الحلم من الشمس») | Single item; content review needed | Remove in the next content pass |
| Ring on Home draws clockwise in Arabic too | Cosmetic | Mirror in RTL |

---

## 7. Security and privacy review

- **Secrets:** `.env` is git-ignored; no keys found in tracked files (pattern scan for Google,
  OpenAI and ElevenLabs keys; the only hits are fake keys in redaction tests). Developer sign-in
  needs role + allow-listed username + a ≥32-character key.
- **Access control (verified):** another learner's data → 403; signed-out → 401; unknown activity →
  404; invalid audio → 400 with no progress change.
- **Input validation:** Pydantic limits on every request; Arabic-only check before grading; audio
  magic-byte/size validation; path-traversal protection on `/audio/*`.
- **Dependencies:** `npm audit` → 0 vulnerabilities. Python audit **not run** (tool not installed).
- **What is stored:** username, Argon2id password hash, session hashes, answers and transcripts,
  scores, mastery, placement reports, monitoring rows (secrets redacted). **Recordings are not
  stored**: Whisper decodes them from memory (`app/speech/stt.py`).
- **Sent to external services:** learner answers to free-writing/speaking scenarios and short
  answers that need a meaning check go to Google Gemini. Speech recognition runs locally.
- No compliance certification is claimed.

---

## 8. Arabic NLP, data and educational quality

**Arabic handling.** Normalisation profiles fold hamza forms, alif maqsura, taa marbuta, tatweel
and diacritics for comparison only; learner-facing text keeps them. CAMeL Tools is used for
morphology (lexicon, lemma lookups, spelling repair in importers) with a fallback when its database
is missing. RTL/LTR mixing is handled with `<bdi>` isolation in the React app. Dialect markers are
checked in free text by the Critic (MSA only).

**Linguistic correctness (live sample).** A learner text with first-person agreement errors
(«انا تشرب», «انا يقرأ») and a taa marbuta slip («الساعه») received exactly those corrections
(«أنا أشرب», «أنا أقرأ كتابًا», «الساعة») with an explanation in English. One sample is not an
accuracy study; no native-speaker accuracy is claimed.

**Datasets (826 records after this audit).** Reading 208, writing 146 (+54 word-writing items built
from vocabulary at runtime), listening 138, speaking 134, vocabulary 182, grammar 18. Sources:
BAREC, Tatoeba, TyDi QA, Wiktionary via Kaikki, Nahw.ai, Arabic Speech Corpus, Common Voice
(allow-listed speakers), team-authored drafts. Every record carries source, licence and attribution;
team drafts are labelled "Team draft"; non-redistributable sources (ArabiaWikiReading, PADT) stay
quarantined. Every recording was checked against its transcript with Whisper.

---

## 9. Test results

| Suite | Result |
|---|---|
| Backend `pytest` (offline, no keys) | **746 passed** (with `FASEEH_DEVELOPER_MODE=false`; with it set to `true` in `.env`, one Streamlit test expects the learner view and fails — environment, not code) |
| Frontend `npm test` | **36 passed**; `tsc` clean; production build OK |
| Content validation | OK (826 records, licences, audio present) |
| HTTP learner scenarios A, D, F, G, H (separate test database) | **34/34 checks passed** |
| In-process scenarios B, C (live Gemini), E (live Whisper) | **B 5/5, C 5/5, E 4/4 passed** |
| Streamlit | Starts and answers its health check; AppTest page tests pass |
| Browser (Edge, headless) | Home light/dark/Arabic, Reading/Vocabulary, Writing/Grammar, Speaking example, Settings, placement go-back and result: rendered as expected |

Scenario detail (expected → actual):

- **A Beginner:** placement completes, writing starts with one word and stops after a miss, all
  skills A1, report says "estimate"; one activity per skill served at the learner's level and
  reviewed by the Critic; progress saved.
- **B Uneven skills:** reading B2, listening B1, writing A2, speaking A1 preserved; overall rounded
  down; practice uses per-skill levels.
- **C Writing:** rubric score 0.84, agreement and spelling errors corrected, Critic approved
  (deterministic + Gemini second opinion), 15.9 s.
- **D Listening:** human recording served, transcript hidden before and revealed after answering.
- **E Speaking:** real recording transcribed exactly (WER 0), accepted, progress updated,
  "pronunciation not measured" reported.
- **F Returning learner:** sign-in again, same progress and placement, recommendation with a reason.
- **G Failure handling:** cross-learner 403, signed-out 401, unknown activity 404, invalid audio 400
  without progress change, empty answer 422.
- **H Retake:** new session, early finish gives a partial report without invented levels, previous
  levels kept.

**Not tested:** Gemini fully unavailable for a whole session in the browser (covered by unit tests
of the time budget and busy breaker); PostgreSQL; the Docker/Zeabur deployment.

---

## 10. Performance and reliability

- Grading with the fallback model: 0.6–1.5 s per call; when the main model is overloaded, the
  first call can still take ~10 s (request timeout) before switching, later calls skip it for 10 min.
- Free writing: rubric + independent second opinion ≈ 16 s (two sequential LLM calls); could be
  parallelised later.
- Speaking: ~6 s for a 3-second clip on CPU (Whisper small, int8).
- Meaning verdicts are cached, so the Critic's re-check is free.

---

## 11. Deployment readiness

Local setup verified on Windows 11 (Python 3.12.2, Node 26.13.1). Docker/Zeabur files exist
(`Dockerfile`, `frontend/Dockerfile`, `zbpack.json`, `docs/guides/deployment.md`) but **no deployment was
done or verified** in this audit. Steps are in `docs/guides/setup-and-troubleshooting.md`.

---

## 12. Remaining risks

1. Free writing and speaking scenarios depend on Gemini; when it is down they are held for review.
2. CEFR labels are corpus estimates cross-checked by an AI rater; learner calibration needs the pilot.
3. Pronunciation feedback is automatic (validated on 30 native recordings, not yet on learners);
   prosody is not assessed.
4. Team drafts (107 items) still need a teacher's approval; C2 reading and writing remain small.
5. The meaning check depends on the LLM's judgement; it is constrained (same meaning only) and the
   Critic re-checks it, but it can still be wrong on edge cases.

---

## 13. Follow-up (27 Nov 2026, evening): the three weaknesses

### Pronunciation scoring — now implemented for read-aloud items

- **How:** a separate acoustic model writes down the *sounds* it hears (no language model, so it
  does not "correct" mispronunciations the way Whisper does):
  `MostafaMaroof/wav2vec2-arabic-phoneme-asr` (Apache-2.0, wav2vec2-XLSR-53 fine-tuned on the Arabic
  Speech Corpus and IqraEval; 3–9 % phoneme error on its test sets). A new phonetiser
  (`app/speech/pronunciation.py`, written for this project) turns the vowelled target sentence into
  the expected sounds (sun/moon letters, hamzat al-wasl, tanween, long vowels, silent alifs; final
  case endings optional). Weighted alignment gives a 0–1 score and word-level feedback such as
  "In «الحَدِيقَةِ», ح sounded like ه".
- **Verdict:** a read-aloud passes when the words are recognised (WER ≤ 0.25) **and** pronunciation
  ≥ 0.6. The Critic recomputes both independently from the stored transcript and phonemes.
- **Validation on 30 human recordings (Nahw.ai, Arabic Speech Corpus, Common Voice):** correct
  readings 0.87–1.00 (median 0.97); a recording of a different sentence ≤ 0.27 (median 0.09);
  planted consonant errors found in the right word 28/28; planted vowel errors noticed 21/29;
  false consonant findings on correct readings 4 in 30 clips. Not yet validated on learner speech.
- **Live:** full pipeline (Whisper + phoneme model + agent + Critic) 3.8 s per answer after a
  one-time 25 s model load; a wrong recording scored 0.0 with specific feedback.
- **Limits (shown in the app):** sounds only — no stress, rhythm or intonation; scenarios are
  judged on words; automatic feedback can occasionally be wrong. Switch off with
  `PRONUNCIATION_ENABLED=false`.

### CEFR levels — independent second opinion now, learner calibration ready for the pilot

- **AI rater** (`python -m app.content.level_review ai`): Gemini rated all 596 corpus items without
  seeing the corpus estimate. Agreement: 35 % exact, 74 % within one band. Where they differ by two
  bands or more the item moves to the midpoint (rounded towards harder): **135 items moved**, mostly
  easier (e.g. «صوت بتي جميل» "Betty's voice is beautiful" had been C1 because the name was not in
  the word list). Listening levels set by clip length/speed are kept (the rater reads text only).
  Both opinions are recorded in each item's `level_note` and in `manifests/level_review.json`.
- **Learner calibration** (`python -m app.content.level_review learners`): from real answers
  (practice + placement) it moves an item one level when ≥ 8 placed learners answered it and the
  evidence is clear. Ready to run after the pilot (`docs/guides/pilot-testing.md`). Tested with synthetic
  data; **no real learner data exists yet**, so levels are still estimates.

### Content volume

- **+25 team items** (Gemini-reviewed, labelled Team draft): 8 reading passages (A1–B1, C2) with 3
  questions each, 5 writing prompts (A1–B1), 6 speaking scenarios with vowelled example answers
  (A1–C2), 6 grammar topics (one per level, 4 exercises each).
- **Topic filter bug fixed:** «له» / «لهم» ("for him/them") were read as «الله» / «اللهم», wrongly
  rejecting ordinary sentences; 34 records came back. Six political/religious listening clips found
  in a second manual read were rejected.
- **More human audio:** C1/C2 listening 12/12 → 16/20 clips (Arabic Speech Corpus, Whisper-checked).
- **Result:** 885 records (was 826). Reading comprehension A1–B1: 4 → 10 questions per level; grammar
  3 → 4 topics per level; speaking scenarios 2 → 3 per level; C2 reading 9 items after the review.

### Sharing with real users

`docs/guides/pilot-testing.md`: HTTPS tunnel from one laptop (verified locally: tunnel host allowed,
unknown hosts refused, sign-up with a Secure cookie, foreign origins refused) or a Zeabur deployment;
what to tell testers; how to calibrate levels afterwards.

### Tests

847 backend tests pass (+101 since the first audit commit: pronunciation, level review, retakes,
meaning check). Frontend 36 tests, type check and build pass.
