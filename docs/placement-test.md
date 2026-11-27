# Placement test

Implementation: `app/placement/engine.py`. API: `POST /learners/{id}/placement/start`,
`GET /placement/{session}`, `POST /placement/{session}/answer` (or `/answer-audio`),
`POST /placement/{session}/finish`, `GET /learners/{id}/placement/latest`. UI: the frontend's
*Placement test* page and the Streamlit *Placement test* page.

## Design

| Section | Items | Item types | Scoring |
|---|---|---|---|
| Reading | 6 | word meaning, sentence translation (MC), passage comprehension (MC) | answer key |
| Writing | up to 5 | ladder: one word → one sentence → a couple of sentences → paragraph → longer text | answer key + AI meaning check (word, sentence); LLM rubric (free text); Critic-checked |
| Listening | 6 | listen and choose / listen and answer (human recordings only, A1–C2) | answer key |
| Speaking | 5 | 4 read-aloud (transcript WER ≤ 0.25) + 1 scenario (rubric) | transcript / rubric |

Only objective items with multiple-choice keys are used for reading and listening, so a verdict
never depends on a free-text judgement.

**Writing ladder (since 27 Nov 2026).** Writing does not use the staircase: it starts with one
Arabic word (A1 vocabulary, "write the Arabic word for: girl"), then one short sentence to
translate (A2), then a couple of sentences (A2 prompt, a pass counts as B1), a short paragraph (B1
prompt, counts as B2) and a longer text (B2 prompt, counts as C1). The first step that is not
passed ends the section, so a beginner never meets a paragraph first. A learner who misses the
first word is placed at A1; if the last writing answer is held for review (no AI available), writing
is reported as *not estimated* instead of a level that would be too low.

**Going back.** The question strip lets the learner reopen any earlier or skipped question and
change the answer before finishing. The item is assessed again (agent + Critic) and the new result
replaces the old one in the estimate; the questions chosen after it are not re-chosen. No result
(right/wrong) is shown during the test; everything is in the final report.

**Adaptive staircase (reading, listening, speaking).** Each skill starts at **B1** (middle of the
scale, so A1 and C2 are both reachable within the item budget). Correct → one level up; incorrect → one level down; an item
the system cannot judge (held for review) leaves the level unchanged. If no unused item exists at
the target level, the nearest level with content is used.

**Skill estimate.** Each judged item contributes ability evidence: its level if correct, one
level below if incorrect. The estimate is the rounded mean of the last four pieces of evidence.
A skill needs at least two judged items; otherwise it is reported as *not estimated* with the
reason. Confidence = 0.9 − 0.25·(spread of evidence) − 0.1·(held items) − penalty for few items,
clamped to [0.1, 0.95].

**Overall level.** Mean of the assessed skill levels, rounded to nearest — or **rounded down when
skills differ by two bands or more**, so a learner with uneven skills starts where the weaker
skills are comfortable. Strengths/weaknesses are skills above/below the overall level.

**Integrity.** Every item is assessed by the regular agent and reviewed by the Critic, but
placement answers do not update mastery item by item; the final report initialises the profile
once. Sessions are persisted (resume after refresh/restart), repeatable, and every report is kept.

## Simulated learners (offline, deterministic)

`tests/test_placement.py` runs mock learners who answer correctly iff an item's level ≤ their
ability. Measured with no LLM (writing therefore unassessed):

| True level | Reading | Listening | Speaking | Writing | Overall |
|---|---|---|---|---|---|
| A1 | A1 | A1 | A1 | not estimated | A1 |
| A2 | A2 | A2 | A2 | not estimated | A2 |
| B1 | B1 | B1 | B1 | not estimated | B1 |
| B2 | B2 | B2 | B2 | not estimated | B2 |
| C1 | C1 | C1 | **B2** | not estimated | C1 |
| C2 | C2 | **C1** | **B2** | not estimated | **C1** |
| mixed (R B2, L A1, S A2) | B2 | A1 | A2 | not estimated | A2 (rounded down: skills differ ≥ 2 bands) |

Known ceiling effects (bold): speaking tops out at B2 because three read-aloud steps from B1 reach
C1 only once and the scenario item needs the LLM; listening's five steps reach C2 too late for a
C2 learner. Both are item-budget limits, documented in the backlog. With an LLM configured the
writing section is estimated as well (tested with a mock LLM in `tests/test_placement.py`).

These are tests of the algorithm against a deterministic learner model, **not** a validation
of the test against real learners. Results are presented as *estimated proficiency*.
