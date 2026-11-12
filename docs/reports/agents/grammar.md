# Grammar Agent — evaluation report

**Purpose.** Explain MSA grammar by CEFR level, generate exercises, correct mistakes with explanations, track grammar weaknesses.

## Implemented functionality
- 12 team-authored topics (2 per level: ال, nominal sentence, past tense, idafa, negation, dual/plurals, كان, إنّ, passive, conditionals, الحال, exception) with English and Arabic explanations, rules, examples, exceptions, 4 exercises each and a CEFR justification
- Exercises with keys and explanations; wrong answers tag the topic as a weakness
- Grammar mastery per topic (BKT) and spaced review of weak topics
- Optional Gemini lesson expansion (summary, extra examples, common mistakes) that cannot change rules or keys

## Data used
Team content (12 topics, 48 exercises), `team_draft`.

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 2 | 2 | 2 | 2 | 2 | 2 |

## Test cases
- tests/test_agents.py::TestVocabularyGrammar (explanations, weakness tags, lesson, topic counts, weakness → recommendation)
- tests/test_architecture.py::test_supervisor_cycles_to_least_recent_activity_after_pool_exhausted

## Results and metrics
All pass. Benchmark verdict accuracy 1.0.

## Known failures
Fixed: weak topics were prioritised immediately, blocking rotation; now they return when their review is due.

## Limitations
- Only 12 topics; content is a draft awaiting review by a qualified Arabic teacher
- Exercises are multiple choice; no free grammar correction exercises
- PADT (non-commercial) could not be used

## Recommendations
- Teacher review, then promote to `approved`
- Add 4–6 topics per level and free-response correction exercises
