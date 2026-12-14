# Faseeh — verified facts for the capstone report

Everything here was checked against the code, the test runs or the git history on 14 Dec 2026.
`[TO FILL]` marks what only the team can supply. Chapter numbers follow the reference report's
structure.

---

## Front matter

- **Title:** Faseeh (فصيح): A Multi-Agent AI Platform for Learning Modern Standard Arabic
- **Team:** Sana `[TO FILL: surname, ID]`, Remaz Sabbagh `[ID]`, Ethar Balubaid `[ID]`, Arwa Bayaqoub `[ID]`
- **Supervisor:** `[TO FILL]` · **Course:** AI492 Capstone `[confirm]` · **Semester/date:** `[TO FILL]`
- **Repository:** github.com/arabic-ai-learning-platform/arabic-ai-learning-platform, branch `feature/reading-agent`

### Abstract — numbers to use
- 6 skill agents (Reading, Writing, Listening, Speaking, Vocabulary, Grammar), plus a Supervisor graph, a Critic and a Progress agent.
- 885 licence-cleared content records from 7 open datasets and 107 team-written items, with 54 more word-writing items built from vocabulary at runtime.
- 151 human listening recordings; no synthetic voices.
- Adaptive placement test with a separate CEFR estimate for each of the four skills.
- Read-aloud pronunciation scoring, validated on 30 native recordings:
  - correct readings scored 0.87–1.00;
  - planted consonant errors were found 28/28.
- Every AI judgement is reviewed by the Critic before it can change a learner's progress.
- Tests: 888 backend + 39 frontend, all passing.
- AI evaluation (two judges from different providers, 9 criteria): 13/13 system areas working, mean quality 4.36/5, 87.5 % of answers rated good, 32/32 objective checks passed (section 6.6).

### Work distribution (from the git history; percentages `[TO FILL]` by the team)
| Member | Contributions (commits, by date) |
|---|---|
| Arwa Bayaqoub | 3 Nov: first prototype (hierarchical multi-agent structure, first React frontend, Faseeh branding, learning journey). 26 Nov: Stage 1 interface improvements (React as the learner product, sign-in screen, navigation and pages, Streamlit limited to a local tool). |
| Sana | 11–14 Nov: dataset-backed Reading agent, Gemini client, six-skill LangGraph core, unified content pipeline and importers, learner database, speech services, placement test, React skill modules, Streamlit app, benchmark and evaluation, documentation. 24 Nov: human-recording import, recording-vs-transcript checks, religion/politics filter. 27–28 Nov: final audit (grading by meaning, faster Gemini, writing ladder, go-back in placement, easier A1/A2, simpler Home, dark mode), pronunciation scoring, AI level review, team content, pilot guide, personal developer keys, sharing script. 14 Dec: evaluation CSV export, learner-facing feedback fixes, report pack. |
| Remaz Sabbagh | 24 Nov: learner UI fixes (clean answer fields, feedback tasks, learner/developer split, grammar lessons). 28 Nov: faster recorded answers (Whisper and the phoneme model run in parallel, streamed progress), clearer placement instructions, Settings icon. 8 Dec: AI evaluation system (Evaluator agent, Claude vs Gemini comparison, system checks). |
| Ethar Balubaid | 27 Nov: Stage 2: real accounts (Argon2id), sessions, learner isolation, developer dashboard, AI monitoring (agent_events, app_logs), database migrations v3–v4, deployment configuration. |

---

## 1. Introduction and background

- **Target learners:** English-speaking adults, complete beginners (A1) to advanced (C2). The interface is in English (LTR) and Arabic (RTL).
- **Problem:**
  - General language apps treat Arabic like any other language: weak right-to-left support, few diacritics, MSA mixed with dialect.
  - They give one global level that hides uneven skills, for example a learner who reads well but speaks poorly.
  - AI tutors give rich feedback but can be wrong, and a wrong AI judgement silently changes the learner's record.
- **Objectives:**
  1. Place each learner at a separate level in each of the four skills.
  2. Serve licence-cleared content at the right level, with human recordings for listening.
  3. Give fast, specific feedback, including on free writing and speaking.
  4. Never let an unchecked AI judgement change the learner's progress.
  5. Adapt future practice to the learner's results.
- **Scope decisions:**
  - MSA only (the Critic checks free text for dialect markers).
  - Content avoids religion, politics and other sensitive topics (filtered automatically).
  - Listening uses human recordings only.
  - Vocabulary and Grammar are taught inside Reading and Writing rather than as separate destinations.
- **CEFR:** six levels A1, A2, B1, B2, C1, C2 (Council of Europe). Faseeh labels its levels as *estimates*.

## 2. Literature review — material we actually used

**Comparable products.** The research is in `FASEEH_FINAL_AUDIT_REPORT.md` §3, with sources.

| Area | Comparable products | Faseeh |
|---|---|---|
| Placement | Duolingo English Test: computerised adaptive test, ML item difficulty, r ≈ 0.73 with TOEFL/IELTS. Babbel: short, light placement. | Adaptive staircase per skill plus a writing ladder; labelled an estimate, not validated. |
| Personalisation | Duolingo: half-life regression for word forgetting. | Bayesian Knowledge Tracing per skill, spaced word review, recurring-mistake tracking, recommendations with reasons. |
| Skills | Kaleela: MSA, five skills. AlifBee: letters → words → sentences. Busuu: CEFR A1–B2. | Four skills A1–C2. No alphabet track yet. |
| Writing feedback | Busuu: native-speaker corrections (minutes to days). | LLM rubric with grounded corrections, a second opinion and the Critic, about 16 s. |
| Speaking | Babbel: speech recognition with pronunciation feedback. Memrise: native videos. | Whisper words plus phoneme-level pronunciation for read-aloud. |
| Listening | Memrise favours native media over synthetic audio. | Human recordings only, transcript hidden until answered. |

**What Faseeh does differently:**
- Every AI judgement is reviewed before it counts.
- Every item carries its source and licence.
- Skill levels are kept separate.

**Academic grounding** (see `REFERENCES.md`):
- Multi-agent LLM systems and LangGraph orchestration.
- LLM-as-a-judge and self-preference bias, which justify cross-judging with two providers.
- Knowledge tracing (BKT) and spaced repetition / half-life regression.
- Computerised adaptive testing.
- Whisper ASR.
- wav2vec 2.0 / XLSR phoneme recognition for pronunciation.
- Arabic NLP: CAMeL Tools morphology, BAREC readability.
- The datasets: Tatoeba, TyDi QA, Wiktionary/Wiktextract, Common Voice, Arabic Speech Corpus, Nahw.ai.

**Research gap:**
- Arabic learning apps do not combine all of the following:
  - per-skill adaptive placement;
  - licence-tracked open content;
  - human-only audio;
  - phoneme-level pronunciation feedback for MSA;
  - an explicit review layer that stops unverified AI judgements from changing learner progress.
- General multi-agent tutors are rarely evaluated per agent with independent judges from two providers.

## 3. Proposed solution

### Overview
- A web app (React) talks to a FastAPI backend.
- Every learner request goes through a **LangGraph StateGraph** (the Supervisor).
- The Supervisor routes to exactly one of six skill agents.
- The Critic reviews every result.
- Only the Progress agent changes the learner model.
- The agents never call each other; they communicate only through the graph state.

### Workflow
1. The learner signs up and takes the placement test (about 15 min) or picks a level.
2. They get a level per skill and an overall level.
3. Home shows a level ring, the suggested next skill with a reason, and four skill cards.
4. Practice: the Supervisor chooses an item. Due review words come first, then unseen items balanced across task types.
5. The learner answers by typing, choosing or recording.
6. The skill agent assesses the answer.
7. The Critic reviews the assessment and can reject it and ask for up to 2 revisions.
8. Approved results update mastery, mistakes, word reviews and recommendations. Unapproved results are "held for review" and do not count.

### Old vs current design (for a comparison table)
| Feature | Prototype (3 Nov 2026) | Current (Dec 2026) |
|---|---|---|
| Orchestration | Hierarchical agent prototype | Compiled LangGraph StateGraph: 11 nodes, conditional edges, bounded Critic loop |
| Content | Synthetic demo catalogue | 885 licence-cleared records from 7 datasets plus team items |
| Assessment | Exact string match | Answer key → AI meaning check → rubric, all reviewed by the Critic |
| Placement | None | Adaptive staircase per skill, writing ladder, go-back, confidence |
| Speaking | None | Whisper transcript plus phoneme-level pronunciation score |
| Accounts | None | Argon2id accounts, HttpOnly sessions, CSRF, learner isolation |
| Evaluation | None | 888 tests, offline/live benchmark, end-to-end scenarios, AI-judge evaluation with two providers |

## 4. System design and architecture

### Layers
1. React learner app.
2. FastAPI API (auth, learner, placement, content, speech and developer routes).
3. Supervisor facade and LangGraph graph.
4. Six skill agents on a shared `ContentSkillAgent` base.
5. Critic.
6. Progress agent and learner model.
7. Services: ContentStore, LLM service (Gemini or mock), speech (faster-whisper and the phoneme model), Arabic text/NLP.
8. SQLite repository (schema v4, migrations, verified backups) and monitoring tables.

### Graph nodes (`app/agents/graph.py`)
- **Select path:** load_learner → understand_request → choose_skill → select_activity → recommend
- **Submit path:** load_learner → resolve_activity → transcribe → assess → critic → (revise: back to assess, at most 2 times) → finalize → update_progress → recommend
- Every node is wrapped by `guarded(...)` for error routing.

### Agents
| Agent | Responsibility |
|---|---|
| Supervisor (graph) | Loads the learner, understands free-text requests, chooses skill and level, routes to one agent, runs the Critic loop, applies progress, refreshes recommendations. |
| Reading | Word meaning, sentence translation, passage comprehension. Answer key, then AI meaning check for free answers. |
| Writing | Write-the-word (A1–A2), translation, dictation from human recordings, free writing (rubric). |
| Listening | Human recordings with multiple-choice or short-answer questions; transcript shown only after answering. |
| Speaking | Read-aloud and repeat-after-audio (word accuracy plus pronunciation); scenarios with an example answer (rubric on the transcript). |
| Vocabulary (inside Reading) | Recognise / meaning / write-the-word items; spaced review. |
| Grammar (inside Writing) | 24 topics (4 per level) with a short lesson and exercises. |
| Critic | Reviews every result before it is shown or counted. |
| Progress agent | The only component that changes the learner model (BKT mastery, reviews, recommendations). |

### Critic checks (`app/services/critic.py`)
1. **Relevance:** the result belongs to this activity.
2. **Completeness.**
3. **Grounding:**
   - feedback is an approved text;
   - a correction is in the answer key;
   - an explanation is an approved criterion.
4. **Independent recomputation of keyed verdicts:**
   - against the answer key, accepting other wording only with a confirmed meaning verdict;
   - for read-aloud, word error ≤ 0.25 and pronunciation ≥ 0.6.
5. **Rubric results:**
   - coverage of every criterion;
   - score consistency;
   - MSA only;
   - grounded corrections (every quoted "original" must be in the learner's text);
   - an independent LLM second opinion;
   - confidence.

**Outcomes:** approved / requires review / rejected (with an optional revision request). Only approved results change progress.

### Learner model
- `LearnerState`:
  - mastery 0–1 per skill;
  - overall level and its source (estimated, self-chosen or placement);
  - attempt history;
  - mistakes by tag;
  - vocabulary review schedule;
  - grammar topic mastery.
- **BKT parameters:** guess 0.2, slip 0.1, learn 0.1, not calibrated on real data.
- Empty answers and recordings with no speech never change mastery.

### Why multi-agent (for a multi-agent vs single-agent table)
- Each assessment type has its own deterministic code path and can be tested alone.
- The Critic is a separate component with its own checks, so a wrong model output cannot reach progress unchecked.
- Content selection is deterministic and licence-tracked, not generated.
- The LLM is used only where needed (free text, meaning checks, request understanding, lesson enrichment).

## 5. Implementation

### Design-to-implementation mapping
| Requirement | File | Detail |
|---|---|---|
| Graph orchestration | `app/agents/graph.py`, `supervisor.py` | StateGraph, 11 nodes, Critic loop ≤ 2 revisions |
| Shared agent base | `app/agents/content_agent.py` | Selection, answer key, meaning check, rubric, pre-checks, learner-facing feedback |
| Skill agents | `app/agents/{reading,writing,listening,speaking,vocabulary,grammar}_agent.py` | One per skill |
| Critic | `app/services/critic.py` | Deterministic checks plus LLM second opinion |
| Meaning check | `app/services/answer_judge.py` | LLM same-meaning verdict, cached so the Critic re-uses it |
| Rubric | `app/services/rubric.py` | Structured JSON rubric (Pydantic) |
| Progress | `app/agents/progress_agent.py`, `app/services/learner_model.py` | BKT, spaced review, recommendations |
| Placement | `app/placement/engine.py` | Staircase, writing ladder, revisits, estimates with confidence |
| LLM | `app/integrations/gemini_client.py`, `llm.py` | Gemini with model fallback, Claude client for evaluation, mock for tests |
| Speech | `app/speech/stt.py`, `recognition.py`, `pronunciation.py` | faster-whisper and phoneme model in parallel |
| Arabic text | `app/services/arabic_text.py`, `arabic_nlp.py`, `arabic_input.py` | Normalisation, CAMeL Tools, Arabic-only input check |
| Content | `app/data/importers/`, `app/content/` | Importers, topic filter, level review, store |
| API and auth | `app/main.py`, `app/api/`, `app/auth/` | FastAPI, Argon2id, sessions, CSRF, developer keys |
| Database | `app/database/` | SQLite, migrations v1–v4, verified backups |
| Monitoring | `app/services/monitoring.py` | agent_events, app_logs, secrets redacted |
| Frontend | `frontend/src/` | React 18 + TypeScript, Vite 6, i18n en/ar, light/dark |
| Evaluation | `app/evaluation/` | Benchmark, AI judge, model comparison, system checks |

### Technology
- Python 3.12, FastAPI, Pydantic 2, LangGraph, SQLite, Argon2id.
- Google Gemini (google-genai); Anthropic Claude (evaluation only).
- faster-whisper (local, CPU, int8).
- `MostafaMaroof/wav2vec2-arabic-phoneme-asr` (Apache-2.0).
- CAMeL Tools.
- React 18, TypeScript, Vite 6.
- Streamlit as a local developer tool.
- pytest and the Node test runner.

### Datasets (885 records)
**Records per skill:** reading 232, writing 153, listening 151, speaking 143, vocabulary 182, grammar 24.

| Source | Licence | Used for |
|---|---|---|
| BAREC (CAMeL Lab) | CC BY-SA 4.0 | Read-aloud sentences; 27,789-word lexicon for level estimation |
| Tatoeba EN-AR (via OPUS) | CC BY 2.0 FR | Sentence reading and translation |
| TyDi QA Arabic (Wikipedia passages) | Apache-2.0 / CC BY-SA | Passage comprehension B2–C2 |
| Wiktionary via Kaikki (Wiktextract) | CC BY-SA 4.0 | Vocabulary, word meaning |
| Nahw.ai tashkeel speech | CC BY 4.0 | Listening, dictation, repeat-after-audio |
| Arabic Speech Corpus | CC BY 4.0 | Listening B1–C2 (studio voice), dictation |
| Common Voice (allow-listed speakers) | CC0 | Listening A1–B2, dictation |
| Faseeh team (107 items) | Team drafts, reviewed by Gemini | Grammar topics, scenarios with examples, reading passages, writing prompts |

**Rejected sources:**
- ArabiaWikiReading: no licence stated; 42,716 rows rejected.
- UD Arabic-PADT: non-commercial licence; 6,075 rows rejected.

**Pipeline:**
- Clean the text.
- Estimate the level from BAREC word bands and length; for Tatoeba, the harder of the two.
- Topic filter: religion, politics and sensitive topics (sexuality, alcohol, drugs, violence).
- Whisper check of every recording against its transcript.
- Speaker allow-lists.
- One validated JSONL file per skill, with source, licence and attribution.
- Rejected items go to `quarantine/` with a reason.

**Level review:**
- An AI rater (Gemini) rated 596 corpus items blind: 35 % exact agreement, 74 % within one band.
- Where the two levels differed by ≥ 2 bands, the item moved to the midpoint, rounded harder: 135 items moved.
- Learner calibration (≥ 8 placed learners per item) is ready but needs pilot data.

### Placement test
| Section | Items | Adaptation | Scoring |
|---|---|---|---|
| Reading | 6 | Staircase from B1 (up after right, down after wrong) | Answer key |
| Listening | 6 | Staircase from B1 | Answer key |
| Speaking | 5 | Staircase from B1 (4 read-aloud + 1 scenario) | Word accuracy and pronunciation / rubric |
| Writing | up to 5 | Ladder: word → sentence → couple of sentences → paragraph → long text; stops at the first miss | Answer key + meaning check; rubric |

**Estimate per skill:**
- Each judged item is evidence: its level if right, one level below if wrong.
- The estimate is the mean of the evidence from the first reversal onwards.
- Confidence falls with spread, held items and few items.

**Overall level:** the mean of the skill levels, rounded down when skills differ by two or more bands.

**During the test:** results appear only at the end, and the learner can go back to earlier questions.

### Speech and pronunciation
- Whisper (faster-whisper, local) gives the words; recordings are decoded in memory and **never stored**.
- The phoneme model (wav2vec2-XLSR fine-tuned on the Arabic Speech Corpus and IqraEval) writes down the sounds heard, with no language model to "correct" them.
- A phonetiser written for Faseeh turns the vowelled target into the expected sounds. It handles:
  - sun/moon letters;
  - hamzat al-wasl;
  - tanween;
  - long vowels;
  - silent alifs;
  - optional final case endings.
- Weighted alignment gives a 0–1 score and word-level findings, e.g. "In «الحَدِيقَةِ», ح sounded like ه".
- **Pass rule:** word error ≤ 0.25 and pronunciation ≥ 0.6.
- **Speed:**
  - about 3.8 s per answer after a one-time model load of about 25 s;
  - Whisper and the phoneme model run in parallel (Remaz, 28 Nov), so recorded answers are about a third faster.
- **Not measured:** stress, rhythm and intonation. The UI says so.

### Security and privacy (implementation)
- **Accounts and sessions:**
  - Argon2id password hashes.
  - Opaque session tokens in HttpOnly SameSite=Lax cookies; only SHA-256 hashes are stored.
  - Learner sessions: 7 days idle, 30 days max. Developer sessions: 30 min idle, 8 h max.
- **Request protection:**
  - CSRF header `X-Faseeh-Request`.
  - Origin allow-list.
  - Lockout with exponential back-off.
- **Data isolation:** every `/learners/{id}` route checks ownership (another learner's data → 403, signed out → 401).
- **Developer access:**
  - Each developer signs in with their username and a personal key (≥ 32 characters), checked with `hmac.compare_digest`.
  - Rotating a key ends that developer's sessions.
- **Monitoring:**
  - `agent_events` (graph runs, routing, agents, Critic, errors) and `app_logs`.
  - Secrets redacted; learner answers not stored in logs.

### Feedback design (14 Dec improvement)
- Answer-key results now tell the learner *why*:
  - "«خطأ» is not one of the options… the right one is «الكتاب»", followed by the grammar rule;
  - "You chose «كتابان», but the right answer is «الكتاب»";
  - "Your answer has 5 words; this task needs at least 12…".
- The internal grading description is no longer sent to learners or judges.

## 6. Testing and evaluation

### 6.1 Automated tests (14 Dec 2026)
- **Backend pytest:** 888 tests, all passing (offline, no API keys; LLMs replaced by deterministic mocks).
- **Frontend Node tests:** 39 passing. TypeScript type check clean; production build OK.
- **Areas covered:**
  - graph and Critic loop;
  - every agent;
  - meaning check;
  - placement (writing ladder, go-back, retakes);
  - progress rules (empty answers do not count);
  - pronunciation;
  - level review;
  - topic filter;
  - auth (sessions, CSRF, isolation, developer keys);
  - database migrations;
  - API;
  - Streamlit pages;
  - evaluation suite (including CSV export);
  - learner-facing feedback.

### 6.2 Benchmark (`python -m app.evaluation.run`, report 12 Nov, 711 records then)
- Normalisation: 12/12.
- Supervisor routing: skill, level and task accuracy 1.0 on 16 requests.
- Keyed assessment (offline): 351 cases, verdict accuracy 1.0 at every skill and level.
  - Critic approved 332 and sent 19 for review.
  - 0 mastery-policy violations.
- Answer-key leakage: 1,167 activities checked, 0 leaks.
- Critic logic: 5/5 behaviours correct.
- LangGraph revision loop: 1 revision, final approved.

### 6.3 End-to-end learner scenarios (27 Nov audit)
- **HTTP scenarios A, D, F, G, H:** 34/34 checks passed.
- **Live scenarios:** B (uneven skills, Gemini) 5/5, C (free writing, Gemini) 5/5, E (speaking, Whisper) 4/4.
- **What each scenario checked:**
  - **A Beginner:** writing starts with one word and stops after a miss; all skills A1.
  - **B Uneven skills:** reading B2, listening B1, writing A2, speaking A1 preserved; the overall level is rounded down.
  - **C Free writing:** rubric score 0.84 in 15.9 s.
    - Agreement errors («انا تشرب» → «أنا أشرب», «انا يقرأ» → «أنا أقرأ») and a taa marbuta slip («الساعه» → «الساعة») were corrected.
    - The Critic approved.
  - **D Listening:** transcript hidden before answering and shown after.
  - **E Speaking:** a real recording was transcribed exactly (word error 0).
  - **F Returning learner:** same progress after signing in again.
  - **G Failure handling:** 403 cross-learner, 401 signed out, 404 unknown activity, 400 invalid audio with no progress change, 422 empty answer.
  - **H Retake:** an early finish keeps the previous levels.

### 6.4 Pronunciation validation (30 native recordings: Nahw.ai, Arabic Speech Corpus, Common Voice)
- Correct readings: 0.87–1.00 (median 0.97).
- A recording of a different sentence: ≤ 0.27 (median 0.09).
- Planted consonant errors found in the right word: 28/28.
- Planted vowel errors noticed: 21/29.
- False consonant findings on correct readings: 4 in 30 clips.
- Not yet validated on learner speech.

### 6.5 CEFR level review
- Gemini rated 596 corpus items blind: 35 % exact agreement, 74 % within one band.
- 135 items moved where the gap was ≥ 2 bands, mostly easier.
  - Example: «صوت بتي جميل» ("Betty's voice is beautiful") was C1 only because the name was not in the word list.
- Listening levels based on duration are exempt, because the rater reads text only.

### 6.6 AI evaluation (Evaluator Agent — LLM-as-a-judge, Remaz's suite)
**Method:**
- Real responses from all 9 agents (about 33 cases) are each judged by **two judges from different providers**, Claude Sonnet 5.5 and Gemini 3.5 Flash.
- Nine criteria, scored 1–5: Privacy, Bias, Accuracy, Relevance, Helpfulness, Arabic language quality, CEFR level alignment, Consistency, Overall.
- Rating from the Overall score: good 4–5, acceptable 3, poor 1–2.
- Problem types: incorrect, incomplete, irrelevant, misleading, privacy, bias, other.

**Model comparison:**
- The same 12 model-dependent cases go through the real agents with Gemini and then with Claude:
  - writing/scenario rubric feedback;
  - meaning checks such as "alot" = "many";
  - request understanding;
  - AI grammar lessons.
- Both judges score both models.
- The winner is decided by mean Overall, then agreement with known answers, then latency.

**System checks:** each area is Working (100 % of its checks pass), Partially Working (≥ 75 %) or Not Working.

**Run 1 (14 Dec 2026, before the feedback fixes):**
- System: 13/13 areas Working.
- 33 agent responses, 59 judgements. Mean Overall 4.2/5; 46 good, 12 acceptable, 1 poor (78 % good).
- Objective checks: 31/32.
- Strongest agent: Critic (4.83). Weakest: Grammar (3.6).
- Helpfulness was the weakest criterion for every agent (3.1–3.4). Learners saw internal grading text instead of a reason.

| Model | Overall | Helpfulness | Arabic quality | Agreement with known answers | Mean latency |
|---|---|---|---|---|---|
| Gemini 3.5 Flash | 3.96 | 3.29 | 4.6 | 0.909 | 1.7 s |
| Claude Sonnet 5.5 | 3.90 | 3.71 | 4.8 | 0.909 | 6.0 s |

- **Self-preference bias observed:**
  - Claude as judge gave Claude 3.67 and Gemini 3.42.
  - Gemini as judge gave Gemini 4.55 and Claude 4.22.
- **Interpretation:**
  - A quality tie: the bias is larger than the 0.06 gap.
  - Claude gave more helpful feedback.
  - Gemini was about 3.5× faster, so it stays as the live model.

**Run 2 (14 Dec 2026, after the learner-facing feedback fixes; the committed `ai_evaluation_latest.*` files):**

| Measure | Run 1 | Run 2 |
|---|---|---|
| System areas Working | 13/13 | 13/13 |
| Judgements (33 agent responses) | 59 | 64 |
| Mean Overall | 4.20 | **4.36** |
| Rated good | 78 % (46) | **87.5 %** (56) |
| Rated poor | 1 | 2 (both the same too-short writing case, see below) |
| Objective checks | 31/32 | **32/32** |
| Weakest agent | Grammar 3.6 | Writing 3.5 (Grammar rose to 4.5) |

**Helpfulness per agent, run 1 → run 2:**

| Agent | Run 1 | Run 2 |
|---|---|---|
| Grammar | 3.4 | 4.25 |
| Vocabulary | 3.17 | 3.83 |
| Speaking | 3.14 | 3.75 |
| Listening | 3.17 | 3.67 |
| Reading | 3.4 | 3.5 |
| Writing | 3.3 | 2.8 |
| Critic | 3.8 | 3.33 |

**Model comparison, run 2:**

| Model | Overall | Helpfulness | Relevance | CEFR alignment | Arabic quality | Agreement | Mean latency |
|---|---|---|---|---|---|---|---|
| Claude Sonnet 5.5 | **4.08** | **3.87** | 4.46 | 4.55 | 4.62 | 0.909 | 9.6 s |
| Gemini 3.5 Flash | 3.90 | 3.33 | 4.19 | 4.30 | 4.50 | 0.909 | 3.4 s |

**Cross-judging, run 2:**
- Claude as judge: Claude 3.58, Gemini 3.36.
- Gemini as judge: Claude 4.58, Gemini 4.50.
- So in run 2 **both judges** preferred Claude, which makes Claude's quality lead more credible than in run 1, when each judge preferred its own model.
- The Claude judge is stricter overall: it scores about 1 point lower than the Gemini judge.

**Conclusion for the report:**
- Claude gives more helpful, better-aligned feedback.
- Gemini is about 2.8× faster (3.4 s vs 9.6 s) and equally accurate on the known answers.
- The live app keeps Gemini for speed and uses Claude as an independent judge.
- Latency varies with provider load: Gemini averaged 1.7 s in run 1 and 3.4 s in run 2.

**Remaining issue found in run 2, fixed afterwards:**
- In the too-short writing case, the new message quoted the scoring threshold ("at least 12 words") while the task asked for 25.
- The message now states the task's own length.
- The judges also noted that a too-short answer gets no rubric feedback on content. That is by design: a deterministic length gate before the LLM.

### 6.7 Performance
- Grading call on the fallback model: 0.6–1.5 s.
- Free writing (rubric plus second opinion): about 16 s.
- Read-aloud with pronunciation: about 3.8 s.
- Meaning verdicts are cached, so the Critic's re-check is free.

## 7. Ethical and professional responsibilities

- **AI oversight:**
  - The Critic gates every AI judgement.
  - Uncertain results are "held for review" and never change progress.
  - The UI states what is and is not measured (e.g. "pronunciation: sounds only, no stress or intonation").
- **Privacy:**
  - Recordings are never stored; speech recognition runs locally.
  - Free-text answers that need the LLM (free writing, scenarios, meaning checks) are sent to Google Gemini. This is stated in the docs.
  - Logs redact secrets and do not store answers.
  - Passwords are stored as Argon2id hashes.
  - API keys live only in `.env` (git-ignored) and are scrubbed from evaluation reports.
- **Content ethics:**
  - Every item has a source and licence; non-redistributable sources are quarantined.
  - Religion, politics and sensitive topics are filtered (with fixes for false positives such as «له» read as «الله», and «كبيرة» → «بيرة»).
  - Human voices only, no synthetic speech.
  - Team drafts are labelled "Team draft" until a teacher reviews them.
- **Bias and fairness:**
  - Every learner gets the same rules.
  - The judges scored Bias 5/5 for all agents in run 1.
  - Cross-provider judging exposes judge self-preference.
- **Honesty:**
  - CEFR results are labelled estimates, not certified levels.
  - No native-speaker accuracy claim.
  - No deployment claimed.

## 8. Challenges and limitations

1. **CEFR levels are estimates:** corpus statistics plus an AI rater. Calibration on learners needs a pilot (tool ready).
2. **Pronunciation:**
   - read-aloud only;
   - validated on native speech, not learners;
   - no prosody;
   - scenarios judged on words.
3. **Gemini dependence:** free writing and scenarios depend on Gemini. When it is down they are held for review; when it is busy, latency rises (fallback models and a time budget limit this).
4. **Content:** the 107 team drafts need teacher review, and the C2 reading/writing bank is small.
5. **Meaning check:** it relies on the LLM. It is constrained and re-checked by the Critic but can still be wrong on edge cases.
6. **Deployment and pilot:**
   - No public deployment verified; sharing so far is via a temporary tunnel from a laptop.
   - No user study yet.
7. **BKT parameters:** not fitted to data.
8. **Problems found and fixed during development** (useful for a "challenges" narrative):
   - "alot" for «كثير» marked wrong → AI meaning check.
   - Saving took 15–45 s when Gemini was busy → model fallback and a low thinking level.
   - Empty answers lowered mastery → now ignored.
   - Placement retake reset levels → fixed.
   - Writing placement started with a paragraph → writing ladder.
   - A1 sentences too hard → stricter level rule and a write-the-word task.
   - Sensitive sentences → topic filter.
   - Synthetic browser voice → removed.
   - Learners could type the target in speaking → recording only.
   - Internal grading text shown as feedback → learner-facing reasons (14 Dec).

## 9. Conclusion and future work

**Conclusion:** the platform works end to end:
- accounts;
- adaptive per-skill placement;
- four skills with vocabulary and grammar inside them;
- reviewed AI feedback;
- pronunciation scoring;
- progress and recommendations;
- bilingual, dark-mode UI;
- monitoring;
- an evaluation suite with two independent judges.

**Future work:**
1. Pilot with real learners, then calibrate item levels from their answers.
2. Teacher review of the team drafts; grow the C2 bank.
3. Alphabet track for absolute beginners.
4. IRT-calibrated adaptive test.
5. Prosody and scenario pronunciation.
6. Verified public deployment (Zeabur files exist).
7. Parallelise the rubric and its second opinion to cut free-writing latency.
8. Fit the BKT parameters to pilot data.

## Appendices — what to include
- **A:** screenshots `[TO FILL — take from the running app]`:
  - Home (light, dark, Arabic);
  - placement question strip and result;
  - Reading with Vocabulary tab;
  - Writing with Grammar lesson;
  - Speaking example and pronunciation card;
  - Progress;
  - developer dashboard.
- **B:** test scenario table (§6.3).
- **C:** test coverage table (§6.1).
- **D:** AI evaluation criteria and results (§6.6, CSV files).
- **E:** sample content items with source and licence (any line from `app/data/learning_content/processed/*.jsonl`).
- **F:** code excerpts:
  - graph construction (`graph.py`, the `add_node` calls);
  - Critic grounding checks (`critic.py`);
  - pronunciation alignment (`pronunciation.py`);
  - placement estimate (`engine.py`).

## Figures and tables to produce (data sources)
| Figure / table | Data |
|---|---|
| System architecture diagram | §4 layers; `FASEEH_COMPLETE_SYSTEM_DOCUMENTATION.md` §2 |
| LangGraph flow (select and submit paths, Critic loop) | §4 graph nodes |
| Content per skill and CEFR level (bar chart) | `python -m app.content.store` coverage or `docs/reports/benchmark_*.md` CEFR table |
| Dataset/licence table | §5 datasets |
| Placement adaptation diagram | §5 placement |
| Pronunciation validation (score distributions) | §6.4 |
| AI-eval criterion means per agent (heatmap) | `ai_evaluation_latest_summary.csv` |
| Claude vs Gemini per criterion (grouped bars) and cross-judging matrix | §6.6 |
| Run 1 vs run 2 Helpfulness (before/after fix) | §6.6 |
