# Faseeh (فصيح) — Complete System Documentation

Faseeh is a web platform that teaches **Modern Standard Arabic (MSA)** to adults whose first language
is not Arabic. This document explains the system as it is implemented on 14 December 2026. Each
capability is marked **Complete**, **Partial** or **Planned**.

---

## 1. Project overview

**Target learners.** English-speaking adults from complete beginners (CEFR A1) to advanced (C2).
The interface is available in English (left-to-right) and Arabic (right-to-left).

**Problem.** General language apps either treat Arabic like any other language (weak support for
right-to-left text, diacritics, MSA vs dialect) or give one global level that hides the fact that a
learner may read well but speak poorly. AI tutors can give rich feedback but can also be wrong.

**Objectives.**
1. Place each learner at a separate level in each of the four skills.
2. Serve licence-cleared content at the right level, with human recordings for listening.
3. Give fast, specific feedback, including on free writing and speaking.
4. Never let an unchecked AI judgement change the learner's progress.
5. Adapt future practice to the learner's results.

**Key capabilities (Complete).** Accounts and isolated progress; adaptive placement test; Reading,
Writing, Listening and Speaking practice with Vocabulary and Grammar inside them; AI meaning
checks for short answers; rubric feedback for free writing and speaking scenarios; a Critic that
reviews every assessment; progress tracking with recommendations; light/dark and English/Arabic
interface; developer dashboard with monitoring; an AI evaluation suite (two independent AI judges,
nine criteria, model comparison, system checks).

---

## 2. System architecture

```
 Learner's browser                                   Team member (local only)
 React app (frontend/, Vite)                         Streamlit tool (app/demo/)
   │ HTTPS JSON + audio, HttpOnly session cookie       │ direct Python calls
   ▼                                                   ▼
 FastAPI backend (app/main.py) ── auth (app/auth) ── developer API (app/api/dev_routes.py)
   │
   ├─► Placement engine (app/placement/engine.py) ──┐  uses the same agents + Critic
   │                                                 │
   ▼                                                 ▼
 Supervisor facade (app/agents/supervisor.py) ─► LangGraph StateGraph (app/agents/graph.py)
      select:  load_learner → understand_request → choose_skill → select_activity → recommend
      submit:  load_learner → resolve_activity → transcribe → assess → critic ─┐
                                                       ▲          revision     │
                                                       └──────── (≤ 2) ◄──────┘
                                         → finalize → update_progress → recommend
            │
   ┌────────┼─────────────┬──────────────┬──────────────┬──────────────┐
 Reading  Writing      Listening      Speaking      Vocabulary     Grammar      (skill agents)
   └──── ContentSkillAgent: selection · answer key · AI meaning check · rubric ────┘
            │                 │                   │                 │
   ContentStore         LLMService           Speech-to-text    Arabic text & NLP
   (approved JSONL)     (Gemini / mock)      (faster-whisper)  (normalisation, CAMeL Tools)
            │                 │
            │            Critic (app/services/critic.py): deterministic checks + LLM second opinion
            │                 │
            └──────────► Progress agent (app/agents/progress_agent.py): BKT mastery, spaced review,
                              recommendations ── SharedMemory ── SQLite repository (app/database)
                                                   └── Monitoring (agent_events, app_logs)
```

### Agent responsibilities

| Agent | Responsible for |
|---|---|
| **Supervisor** (LangGraph graph) | Loads the learner, understands free-text requests, chooses the skill and level, routes to one skill agent, runs the Critic loop, applies progress, refreshes recommendations. Agents never call each other. |
| **Reading** | Word meaning, sentence translation and passage comprehension; answer key, then AI meaning check for free answers. |
| **Writing** | Write a word (A1–A2), translate a sentence, dictation (human recordings), free writing (rubric). |
| **Listening** | Human recordings with multiple-choice or short-answer questions; transcript revealed only after answering. |
| **Speaking** | Read aloud and repeat-after-audio (Whisper transcript, word accuracy), scenarios with an example answer (rubric on the transcript). |
| **Vocabulary** (supports Reading) | Recognise / meaning / write-the-word items, spaced review of words. |
| **Grammar** (supports Writing) | 18 topics (3 per level) with a short lesson and exercises. |
| **Critic** | Reviews every result before it is shown or counted (section 8). |
| **Progress agent** | The only component that changes the learner model. |

### Learner model and persistence

`LearnerState` holds per-skill mastery (0–1), overall level and its source (estimated, self-chosen,
placement), attempt history, mistakes by tag, vocabulary review schedule and grammar topic
mastery. It writes through to SQLite (`var/faseeh_learners.sqlite3`; schema v4 with migrations and
verified backups). Accounts, sessions and monitoring live in the same database.

### Communication

The React app calls the API at `/api` (proxied to FastAPI in development, nginx in production) with
an HttpOnly, SameSite=Lax session cookie and a CSRF header. Every `/learners/{id}` route checks that
the learner belongs to the signed-in account. Streamlit imports the backend in-process and runs only
on 127.0.0.1.

---

## 3. Learning experience (end to end)

1. **Sign up / sign in** (username + password). New learners see a welcome page: take the placement
   test (recommended) or pick a level.
2. **Placement test** (~15 minutes): reading, writing, listening, speaking (section 5). Results only
   at the end; questions can be revisited.
3. **Result:** a level per skill, an overall starting level and "How this was calculated".
4. **Home:** a level ring (A1→C2), the suggested next skill with a reason, and four skill cards.
5. **Practice:** the learner opens a skill (or the suggestion). The Supervisor picks an item at that
   skill's level: due review words first, then unseen items balanced across task types.
6. **Answer:** typed (Arabic-only check where needed), chosen, or recorded.
7. **Assessment:** the skill agent judges it; the Critic reviews; a rejected rubric judgement can be
   redone once or twice; anything the Critic cannot approve is "held for review" and does not count.
8. **Feedback:** right/wrong, correction, explanation, the correct answer, the transcript or
   translation, rubric scores and an example answer where relevant.
9. **Progress:** approved results update mastery, mistakes, word reviews and recommendations; the
   Progress page shows levels, mastery and history.
10. **Next time:** the learner signs in and continues from the same state; recommendations reflect
    recent mistakes and the weakest skills.

---

## 4. The four primary skills

**Reading (Complete).** Tasks: word meaning (MC or typed), sentence translation (MC), passage
comprehension (MC). The Vocabulary tab adds word search, word practice and a "your words" panel.
Lessons can be opened for an item (glossary, structure notes).

**Writing (Complete).** Tasks: write the Arabic word (A1–A2, from approved vocabulary), translate a
sentence (answer key, then rubric for other correct wordings), dictation from human recordings
(word-by-word comparison), free writing (rubric: task, grammar, vocabulary, spelling, with grounded
corrections). The Grammar tab offers topic lessons (rule + three examples first) and exercises.

**Listening (Complete).** 138 human recordings (Nahw.ai volunteers, Arabic Speech Corpus studio
voice, allow-listed Common Voice speakers), A1–C2. The question is answered before the transcript
and translation are shown. No synthetic voices.

**Speaking (Complete for read-aloud, partial for scenarios).** Read-aloud and repeat-after-audio:
Whisper transcribes the words (accepted at ≤ 25 % word error) **and** a phoneme model checks every
sound against the vowelled target (pass ≥ 0.6), naming typical confusions such as ح/ه, ع/ء, ق/ك,
ص/س and wrong or missing vowels when vowels are clearly off. Scenarios: the learner sees the
situation, the points to include and a model answer, records an answer, and the transcript is
scored with a rubric. **Stress, rhythm and intonation are not measured**, and scenario answers are
not checked sound by sound — the interface says so.

**How Vocabulary and Grammar support them.** They are tabs inside Reading and Writing instead of
separate destinations. Words met in reading become due for review and come back as word items in
Writing; grammar mistakes feed grammar recommendations.

---

## 5. Placement assessment

| Section | Items | How it adapts | Scoring |
|---|---|---|---|
| Reading | 6 | Staircase from B1: one level up after a right answer, one down after a wrong one | Answer key (multiple choice) |
| Listening | 6 | Staircase from B1 | Answer key |
| Speaking | 5 | Staircase from B1 (4 read-aloud + 1 scenario) | Transcript word accuracy / rubric |
| Writing | up to 5 | Ladder: word → sentence → couple of sentences → paragraph → long text; stops at the first miss | Answer key + meaning check; rubric |

**Estimate per skill:** each judged item is evidence of ability (its level if right, one below if
wrong); the estimate is the mean of the evidence from the first change of direction onwards, with a
confidence that falls with spread, held items and few items. A skill needs two judged items (a
writing learner who misses the very first word is A1). **Overall:** mean of skill levels, rounded
down when skills differ by two bands or more.

**Limitations (stated in the UI):** an estimate from a short test, not a certified CEFR result; item
levels come from corpus statistics, not calibration with learners.

**Retakes:** a new session; the newest report is shown; a retake finished without answers changes
nothing; skills a retake did not assess keep their mastery.

---

## 6. AI and Arabic NLP

**Gemini** (`app/integrations/gemini_client.py`, `llm.py`): structured JSON output validated with
Pydantic schemas; retries; immediate fallback to the next model on overload, timeout or 504; low
thinking level for speed; a 45 s budget per call and a 2-minute busy breaker. Used for: free-writing
and scenario rubrics, the Critic's second opinion, the meaning check, optional lesson enrichment and
free-text request understanding. A deterministic mock is used in tests.

**Meaning check** (`app/services/answer_judge.py`): after the answer key fails, the model decides
whether a short answer means the same as an accepted answer (synonyms and spelling slips accepted;
different meanings rejected; for Arabic answers, another correct word or small spelling slips).
Verdicts are cached so the Critic re-uses them.

**Speech recognition** (`app/speech/stt.py`): faster-whisper (local, CPU, int8), Arabic, decoded from
memory, voice-activity trimming; recordings are never stored.

**Pronunciation** (`app/speech/pronunciation.py`): `MostafaMaroof/wav2vec2-arabic-phoneme-asr`
(Apache-2.0) writes down the sounds heard; a phonetiser written for Faseeh turns the vowelled target
into the expected sounds (article and sun letters, hamzat al-wasl, tanween, long vowels, silent
letters; final case endings optional). A weighted alignment gives the score and word-level findings.
Validated on 30 native recordings (correct 0.87–1.00, wrong sentence ≤ 0.27, planted consonant errors
28/28). Runs locally on CPU (~1.3 GB, downloaded on first use).

**Arabic text processing** (`app/services/arabic_text.py`): normalisation profiles (hamza forms, alif
maqsura, taa marbuta, tatweel, diacritics) used for comparison only; word-error metrics.
**CAMeL Tools** (`app/services/arabic_nlp.py`): morphology database (MSA) used for analysis, lemma
lookups and importer spelling repair, with a fallback when the database is not installed.
**Arabic-only input check** (`app/services/arabic_input.py` + browser twin): rejects Latin text in
Arabic answers before grading. **Topic filter** (`app/content/topic_filter.py`): keeps religion,
politics and other sensitive topics out of all content.

---

## 7. Datasets

| Source | Licence | Used for | Records |
|---|---|---|---|
| BAREC (CAMeL Lab) | CC BY-SA 4.0 | Read-aloud sentences; lexicon for level estimation | 78 |
| Tatoeba EN-AR | CC BY 2.0 FR | Sentence reading and translation | 155 |
| TyDi QA (Arabic Wikipedia) | Apache-2.0 / CC BY-SA | Passage comprehension B2–C2 | 38 |
| Wiktionary via Kaikki | CC BY-SA 4.0 | Vocabulary, word meaning | 239 |
| Nahw.ai tashkeel speech | CC BY 4.0 | Listening, dictation, repeat-after-audio | 132 |
| Arabic Speech Corpus | CC BY 4.0 | Listening B1–C2 (studio voice), dictation | 62 |
| Common Voice (allow-listed speakers) | CC0 | Listening A1–B2, dictation | 56 |
| Faseeh team | team-authored drafts (Gemini-reviewed) | Grammar topics, scenarios with examples, reading passages, writing prompts | 107 |

Processing: importers (`app/data/importers/`) clean text, estimate the level (word bands from BAREC
+ length, the harder of the two for Tatoeba), filter topics, check every recording against its
transcript with Whisper, apply speaker allow-lists and write one validated JSONL file per skill
with source, licence and attribution. Rejected records go to `quarantine/` with a reason.
ArabiaWikiReading (unverified licence) and UD Arabic-PADT (non-commercial) are never written.
Total: **885 records** + 54 word-writing items generated at runtime from vocabulary.

**Level review.** Corpus levels are cross-checked by an independent AI rater
(`python -m app.content.level_review ai`; 596 items, 74 % within one band; 135 items moved where the
two differed by ≥ 2 bands) and can be calibrated from real learners' answers after a pilot
(`python -m app.content.level_review learners`). Team items keep their curriculum level. Content shown to
learners is labelled "Reviewed content" (dataset) or "Team draft".

---

## 8. Evaluation

**Per answer.** Keyed items: exact → normalised → AI meaning check. Free text: deterministic
pre-check (enough Arabic, not English) → rubric → Critic. **The Critic** checks relevance,
completeness, that feedback/corrections/explanations come from approved content, an independent
answer-key comparison (accepting a different wording only with a confirmed meaning verdict),
rubric coverage and score consistency, MSA-only text, grounded corrections (every "original" quoted
must be in the learner's text), an independent second opinion and confidence. Outcomes: approved,
requires review, rejected (with an optional revision request). Only approved results change progress.

**System quality.** 888 backend tests, 39 frontend tests, an AI evaluation with two independent judges
([evaluation/ai-evaluation.md](evaluation/ai-evaluation.md)), an offline benchmark
(`python -m app.evaluation.run --offline`), a live benchmark with Gemini and Whisper, content
validation, and end-to-end learner scenarios (see the audit report).

---

## 9. Personalisation

- **Mastery** per skill with Bayesian Knowledge Tracing (guess 0.2, slip 0.1, learn 0.1; not
  calibrated on real data). The level for each skill comes from its mastery.
- **Selection:** due review words first, then unseen items balanced across task types, then the
  least recently attempted.
- **Recommendations** with plain reasons: due word or grammar reviews, weak grammar topics, repeated
  mistake types, the weakest skills, and a "stretch" item when a skill is strong.
- **What does not count:** results the Critic did not approve, empty answers, recordings with no
  speech.

---

## 10. Technical implementation

| Layer | Technology |
|---|---|
| Backend | Python 3.12, FastAPI, Pydantic 2, LangGraph, SQLite, Argon2id |
| AI | Google Gemini (google-genai), faster-whisper, CAMeL Tools |
| Frontend | React 18 + TypeScript, Vite 6, plain CSS with theme variables, English/Arabic i18n |
| Local tool | Streamlit (`app/demo/`) |
| Tests | pytest, Node test runner, Playwright (manual screenshots in this audit) |
| Deployment files | `Dockerfile`, `frontend/Dockerfile` + nginx, `zbpack.json` (Zeabur) — not deployed in this audit |

Status summary: **Complete** — accounts, placement, four skills, read-aloud pronunciation scoring,
Critic, progress, recommendations, AI level review, bilingual and dark UI, monitoring.
**Partial** — scenario pronunciation and prosody, learner-calibrated levels (tool ready, needs pilot
data), team drafts awaiting teacher review, small C2 reading/writing bank. **Planned** — alphabet
track, IRT-calibrated adaptive test, verified public deployment.
