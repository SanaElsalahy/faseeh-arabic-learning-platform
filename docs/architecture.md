# Architecture

```
 Browser (React, frontend/)           Streamlit dev dashboard (app/demo/)
        │  HTTP/JSON, multipart audio            │ direct Python calls
        ▼                                        ▼
 FastAPI (app/main.py) ───────────────► Supervisor facade (app/agents/supervisor.py)
                                              │ invoke()
                                              ▼
                        LangGraph StateGraph (app/agents/graph.py)  ── InMemorySaver checkpoints / session
   select:  load_learner → understand_request → choose_skill → select_activity → recommend
   submit:  load_learner → resolve_activity → transcribe → assess → critic ─┐
                                                      ▲                     │ revision requested
                                                      └──── (≤ CRITIC_MAX_REVISIONS) ◄─┘
                                       → finalize → update_progress → recommend
                                              │
        ┌──────────────┬──────────────┬───────┴──────┬──────────────┬──────────────┐
   ReadingAgent   WritingAgent   ListeningAgent  SpeakingAgent  VocabularyAgent  GrammarAgent
        └───────── ContentSkillAgent base: selection, answer keys, rubric ─────────┘
              │                    │                   │                  │
     ContentStore (approved   LLMService (Gemini /  SpeechToText       Arabic text &
     JSONL, app/content/)     Mock / Null)          (faster-whisper)   NLP (CAMeL)
                                    │
                               Critic (app/services/critic.py) ── second opinion via LLM
                                    │
                               ProgressAgent ── SharedMemory ── SqliteLearnerRepository
                                    │
                               PlacementEngine (app/placement/) uses agents + Critic + repo
```

## Components

**Supervisor (LangGraph).** A typed `GraphState` (TypedDict) carries learner snapshot, request,
activity, answer, transcript, ASR metadata, agent result, Critic report, revision count, progress
update, recommendations, error and an append-only `trace`. Every node is wrapped: an exception
becomes `state["error"]` with a kind (`not_found`, `invalid_input`, `unavailable`, `internal`) and
the conditional edges route to `END`; the facade re-raises the original exception type. Agents
never call each other: they communicate only through the graph state. Runs are checkpointed per
`session_id` (thread id), so a session's last state can be inspected with `graph.get_state`.

**Request understanding.** `app/agents/intent.py` parses English/Arabic keywords for skill, CEFR
level and task; only when no skill is found and an LLM is configured is Gemini asked, with a
validated `Intent` schema.

**Skill choice.** If the learner did not name a skill, the Progress agent picks one: recurring
weaknesses first, then grammar weaknesses, then due vocabulary, then the least-mastered skill.
The level is the **per-skill** level (from placement or practice), not the overall band.

**Agents.** All six extend `ContentSkillAgent`: learner-aware selection (due items first, then
unseen items balanced across task types, then least recently attempted), answer-key assessment
(exact, then normalized, explicit alternatives), then — for free-text answers that do not match —
an **AI meaning check** (`app/services/answer_judge.py`: same meaning, synonyms and spelling slips
accepted, e.g. "alot" for كثير), and LLM rubric
assessment for free production with a deterministic pre-check (enough Arabic text). Each result
states what was `measured` and what was `not_measured`.

**Critic.** Deterministic checks on every result (relevance, completeness, approved feedback /
correction / explanation, independent answer-key re-computation, confidence, verdict–feedback
consistency, CEFR alignment). The answer-key re-computation accepts a non-matching answer only
when the AI meaning check confirms it (the verdict is cached, so the Critic re-uses it without a
second call, and a "correct" verdict without that confirmation is rejected). Rubric results add: criteria coverage, score consistency, verdict
follows from scores, feedback present, MSA-only (dialect markers), grounded corrections (every
quoted "original" must be in the learner's text) and an independent LLM second opinion. Outcomes:
`approved`, `requires_review`, `rejected`; rubric failures may request a revision.

**Progress agent.** The only component that changes mastery, and only for approved results that
contain an answer (an empty answer is refused by the API, and "no speech heard" changes nothing):
BKT update per skill, mistakes, vocabulary spaced repetition (interval doubles to 30 days),
grammar topic mastery and review schedule, level refresh, recommendations, placement initialisation.

**Persistence.** `SharedMemory` holds the working `LearnerState` and writes through to the
`LearnerRepository` (SQLite). A restarted process hydrates state from the database.

**Gemini.** `gemini_client.generate_text` retries transient errors (408/429/5xx, timeouts) with
exponential backoff, retries empty responses, and falls back to the next model in
`GEMINI_FALLBACK_MODELS` when the configured model is retired (HTTP 404), overloaded (429/503),
times out or returns 504 — at once, without backoff on the busy model. Requests use a low thinking
level (`GEMINI_THINKING_LEVEL`, default `low`) and a 10 s request timeout; one call has a 45 s
budget, after which Gemini is treated as busy for 2 minutes and answers are held for review.
`GeminiLLM.generate_json` appends the Pydantic JSON Schema and validates the response.

**Speech.** STT: `FasterWhisperSTT` (local, CPU, int8, model cached once per process), optional
`OpenAISTT`, `MockSTT`. No synthetic voices are used for learners: listening plays
human recordings only, and the browser text-to-speech button was removed from the React app.
Listening never uses Whisper. See [speech-architecture.md](speech-architecture.md).

## Request walkthrough: submitting a spoken answer

1. `POST /learners/{id}/submit-audio` with the activity id and the recording.
2. `load_learner` hydrates the learner; `resolve_activity` finds the activity in the content store.
3. `transcribe` validates the audio (magic bytes, size) and runs Whisper (`language="ar"`).
4. `assess`: the Speaking agent compares the transcript with the target (WER/CER, missing words).
5. `critic`: deterministic checks; result approved.
6. `finalize` builds the learner-facing feedback; `update_progress` updates speaking mastery and
   stores the attempt (no audio stored); `recommend` refreshes next steps.
7. The response includes the transcript, ASR metadata, Critic checks and the full trace.

## Backward compatibility

The original endpoints (`/profile`, `/progress`, `/next-task`, `/activities`, `/submit`) and the
synthetic catalog remain; the catalog is used only if no approved content exists for a request
(labelled "synthetic demonstration catalog"). The team pipeline (`docs/faseeh_pipeline/`) and the
Reading agent's pipeline mode (`ReadingAgent(dataset_path=...)`, `python -m app.agents.reading_agent`)
still work on a local pipeline `reading.jsonl`.
