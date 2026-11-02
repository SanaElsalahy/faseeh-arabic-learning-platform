# Architecture and implementation plan

## Agreed system shape

A hierarchical flow coordinates specialist capabilities around one learner state:

1. **Learner state:** BKT mastery estimates per skill.
2. **Supervisor:** selects the next task from mastery and applies a confidence/policy guard.
3. **Skill capabilities:** task and answer logic organized by skill. The first slice covers vocabulary and grammar; other capabilities can be added behind the same interfaces.
4. **Critic:** checks feedback before returning it. Current checks are deterministic and intentionally modest.
5. **Tutor (planned):** retrieve approved passages from a curated MSA knowledge base, draft an explanation, and verify that it is supported before display.

## Request flow in this prototype

`GET /learners/{id}/next-task` selects the weakest known A1 skill (or a default placement task). `POST /learners/{id}/submit` grades the answer against the demo catalog, updates BKT, asks the critic to validate feedback, and returns the result. `GET /learners/{id}/progress` returns the current mastery estimates.

## Boundaries and next milestones

- **Now:** API contracts, deterministic baseline, replaceable modules, and demo content.
- **Next:** placement workflow, persistent storage, human-labeled answer schema, error taxonomy, and content authoring format.
- **Then:** retrieval over approved learning passages and an LLM adapter behind a provider-neutral interface; retain a no-RAG baseline for evaluation.
- **Evaluation:** hold out a fixed test set; report learner model AUC/accuracy, evaluator accuracy/macro-F1, tutor human ratings and Recall@k, and adaptive versus fixed/random simulation outcomes as described in the proposal.

This repository must not imply that a model or data source is validated until the team runs and documents the planned evaluation.
