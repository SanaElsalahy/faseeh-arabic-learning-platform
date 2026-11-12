# Learner progress

## Database (`app/database/repository.py`)

SQLite file at `LEARNER_DB_PATH` (default `var/faseeh_learners.sqlite3`), created and migrated on
start (`schema_version` table; migrations never drop data). `LearnerRepository` is the abstract
contract; the SQL avoids SQLite-only features apart from `INSERT OR IGNORE`/`ON CONFLICT`, which
PostgreSQL supports with `ON CONFLICT DO NOTHING/UPDATE`.

| Table | Contents |
|---|---|
| `learners` | id, current level, level source (estimated / self_selected / placement), timestamps |
| `sessions` | session id, learner, first/last activity, request count |
| `attempts` | unique `attempt_key` (idempotency), skill, activity, task, level, answer (≤ 2000 chars), correct, score, Critic decision, approved, state_updated, revisions, error tags, metrics |
| `skill_mastery` | per learner and skill: mastery, approved and correct attempt counts |
| `vocabulary_mastery` | word, status (learning / known), streak, exposures, interval, last seen, next review |
| `grammar_mastery` | topic, attempts, correct, BKT mastery |
| `review_schedule` | item type (vocabulary / grammar), item id, due date, interval, repetitions, last result |
| `mistakes` | skill, error tag, activity |
| `recommendations` | last 20 snapshots per learner (JSON) |
| `placement_sessions`, `placements` | in-progress session payloads and final reports |

Not stored: raw audio (only the transcript and ASR metadata in `metrics`), API keys, secrets.

## Rules

- **Only Critic-approved results change mastery** (`ProgressAgent.apply`). `requires_review` and
  `rejected` attempts are stored with `critic_approved = 0`, `state_updated = 0`.
- **Duplicate submissions**: a `submission_id` makes the attempt key deterministic; a repeat
  returns the original response with `duplicate: true` and stores nothing new.
- **Mastery**: BKT update per skill (guess 0.2, slip 0.1, learn 0.1 — uncalibrated defaults).
- **Per-skill levels**: `level_for_value(mastery)` with bands at .35/.50/.65/.78/.90. The overall
  level is the band of the mean mastery, except right after placement or a self-selected level.
- **Spaced repetition**: vocabulary interval 1 day → doubles on each correct answer up to 30 days,
  resets to 1 on an error; 3 correct in a row = known. Grammar topics follow the same rule.
- **Weaknesses**: an error tag seen twice in a skill is recurring; a grammar topic with ≥ 2
  attempts and < 60% correct is weak.
- **Recommendations** (in order): due reviews, weak grammar topics, recurring errors, the two
  least-mastered skills (with available content counts), one stretch item above the strongest skill.

## Placement

See [placement-test.md](placement-test.md). The report initialises every skill's mastery at the
band of its own estimate (unassessed skills use the overall level) and is stored in `placements`;
the Supervisor then selects content per skill at those levels.
