# Selected hierarchical multi-agent architecture

The implementation follows the team's selected flow exactly. The Supervisor is the only controller; the four specialists share one learner state, and one centralized Critic checks every specialist result before it can reach the learner.

```mermaid
flowchart LR
    LS[Shared Learner State] --> SUP[Supervisor]
    SUP --> READ[Reading Agent]
    SUP --> LISTEN[Listening Agent]
    SUP --> SPEAK[Speaking Agent]
    SUP --> WRITE[Writing Agent]
    READ --> CRITIC[Critic Check]
    LISTEN --> CRITIC
    SPEAK --> CRITIC
    WRITE --> CRITIC
```

## Layer 1: shared learner state

`SharedMemory` stores one `LearnerState` per learner, not separate profiles per skill. It holds level, BKT mastery for Reading, Listening, Speaking, and Writing, attempt history, mistakes, recurring weaknesses, vocabulary status, and next review dates. The same state object is passed to each agent by the Supervisor. Vocabulary review uses a small deterministic interval rule that lengthens after a correct review and resets after a miss.

BKT updates are skill-specific. A correct or incorrect answer changes only that skill's probability. The starting guess, slip, and learning parameters are transparent demonstration values and must be calibrated with project data before research claims are made. The estimated level maps the average mastery into A1–C2; the activity endpoint can also accept an explicit level.

## Layer 2: Supervisor

`app/agents/supervisor.py` is the sole central coordinator. It reads shared state, derives the learner level, routes by requested skill or chooses a least-mastered/recurring-weakness skill, selects an activity, invokes the matching specialist, requests Critic review, applies the policy guard, and updates state only after approval. No other module independently coordinates agents.

Cross-skill recovery is enabled through shared vocabulary and mistake memory. A vocabulary item due for review can guide activity selection in another requested skill when the catalog contains a matching item. Recurring weaknesses influence the next recommended skill. The demo catalog is small, so these choices are deterministic and limited by available content.

## Layer 3: four specialist agents

All agents implement the same `SkillAgent` interface and return the common `AgentResult` schema.

- **Reading:** synthetic word, sentence, and passage comprehension.
- **Listening:** answer-key assessment when an audio reference is supplied. No audio playback or generation is shipped yet.
- **Speaking:** compares a supplied transcript to a target as a text-only demonstration. Audio submissions are routed to review; speech recognition and pronunciation scoring are not implemented.
- **Writing:** synthetic word, sentence, and passage production checked against a deterministic answer key.

Every skill has a word, sentence, and passage activity at each CEFR level A1, A2, B1, B2, C1, and C2. They are synthetic examples, not validated curriculum content.

## Layer 4: Critic and policy guard

The centralized deterministic Critic checks the Pydantic result schema, activity and skill match, required feedback/evidence, allowed feedback, correction and explanation against approved activity content, and confidence. It returns `approved`, `rejected`, or `requires_review`. The policy guard only presents feedback for an approved result. Rejected or uncertain results receive a fixed safe fallback; the attempt is recorded, while BKT and mistake/vocabulary updates wait for approval.

This is a baseline rule checker, not an AI critic or a guarantee of educational correctness. In a later phase, curated and licensed learning passages can support stronger explanation checks and retrieval. No external AI service or API key is required by this version.

## Request workflow

1. The learner requests a task or names a skill.
2. The Supervisor reads the learner's shared state and chooses skill, level, and activity.
3. The selected specialist processes the submission using the same shared state.
4. The Critic reviews the structured result before presentation.
5. The policy guard returns verified demo feedback only when approved; otherwise it returns the safe fallback.
6. The shared history records the attempt. Approved results update the relevant BKT value, mistakes, vocabulary schedule, and level for the next Supervisor decision.


## Activity and level progress as exposed to the UI

The Supervisor filters the synthetic catalog by the shared estimated level and selected skill, then prioritizes due vocabulary. Within that set it selects an unattempted activity first; after the small set is exhausted, it selects the least recently attempted item. This is deterministic rotation, not random exercise generation. Attempts are recorded even when the Critic requires review, so requesting the next activity can move forward without repeating the same pending item.

The shared CEFR estimate is recomputed from the arithmetic mean of all four skill BKT probabilities. The deterministic mapping in learner_model.py assigns bands at 0.35, 0.50, 0.65, 0.78, and 0.90. These are prototype estimate ranges only. The backend does not track a learner's completed CEFR curriculum, promotion requirements, or historical level transitions. Per-skill approved activity counts are derived from the shared attempt history; recent history is a separate, last-20 view.
