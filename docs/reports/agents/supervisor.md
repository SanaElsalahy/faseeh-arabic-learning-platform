# Supervisor (LangGraph) — evaluation report

**Purpose.** Understand learner requests, choose skill and level from the learner state, route to one specialist agent, coordinate the Critic and the Progress agent, return the final response.

## Implemented functionality
- Typed `GraphState`, 11 nodes, conditional edges, per-node error capture (`not_found`, `invalid_input`, `unavailable`, `internal`) routed to END
- Select flow: load_learner → understand_request → choose_skill → select_activity → recommend
- Submit flow: load_learner → resolve_activity → transcribe → assess → critic → (revise → assess, max `CRITIC_MAX_REVISIONS`=2) → finalize → update_progress → recommend
- Intent parsing (English + Arabic keywords; Gemini only when no skill is found)
- Per-skill level selection (placement/practice), not the overall band
- InMemorySaver checkpoints per session id; full step trace with timings in every response
- Idempotent submissions via `submission_id`

## Data used
Learner state (SQLite), approved content via agents.

## CEFR coverage
Operates on all levels A1–C2 through the skill agents.

## Test cases
- tests/test_critic_graph.py::TestGraph (definition, revision loop retries once then approves, loop is bounded, LLM failure degrades to review, unknown activity / missing content errors, trace and checkpoint, STT node with mock provider)
- tests/test_critic_graph.py::TestRouting (7 keyword intents, free-text routing or clarification, LLM fallback, least-mastered skill)
- tests/test_architecture.py (original routing, rotation, BKT, shared state)

## Results and metrics
All listed tests pass. Benchmark: routing skill/level/task accuracy 1.0 on 16 requests; revision loop passed; median graph latency 21–31 ms per keyed submission (offline, SQLite + CAMeL loaded).

## Known failures
None open.

## Limitations
- Intent parsing is keyword-based; ambiguous requests in other languages need Gemini
- The checkpointer is in memory (sessions survive within a process; learner state itself is persisted in SQLite)
- Routing accuracy measured on 16 hand-written requests only

## Recommendations
- Persist checkpoints with `langgraph-checkpoint-sqlite` if session replay across restarts is needed
- Collect real learner requests to extend the routing benchmark
