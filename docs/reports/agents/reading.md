# Reading Agent — evaluation report

**Purpose.** Word meaning, sentence and passage reading, comprehension questions, translation assistance, assessment and level-appropriate lessons.

## Implemented functionality
- Approved content mode (default) and pipeline mode (`dataset_path`, the original team pipeline file)
- Tasks: word_meaning (Wiktionary glosses), read_sentence (Tatoeba, multiple-choice translation), comprehension (TyDi QA passages B2–C2; team passages A1–B1 with MC questions)
- Deterministic evaluation: exact → normalized → listed alternatives; open answers that differ are held for review (optional Gemini verdict is advisory only)
- Lessons: offline template, or Gemini (vocabulary, structure notes, diacritics verified to add vowels only, practice questions); generated content that reveals an answer is redacted
- Vocabulary assistance: glossary of words in a text via CAMeL lemmatization + approved vocabulary, excluding answer keys
- Translation revealed only after answering

## Data used
Tatoeba (100), TyDi QA (45), Kaikki word meanings (60), team passages (12).

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 34 | 34 | 34 | 45 | 45 | 25 |

## Test cases
- tests/test_agents.py (every level serves approved content; correct/wrong; MC comprehension; listed alternatives only; open answer held; offline lesson has no answer; glossary excludes answer)
- tests/test_reading_agent.py (96 tests: dataset validation, four tasks, Gemini mocked: request shape, failures, timeouts, malformed JSON, key redaction, leak redaction; integration with Supervisor/Critic/API; manual CLI)

## Results and metrics
All pass. Benchmark verdict accuracy 1.0 on keyed reading cases after expectation correction; 0 leaks.

## Known failures
None open.

## Limitations
- C2 has 25 items, only comprehension (TyDi) + sentences
- TyDi questions are factual look-ups, not graded pedagogical questions
- Levels are estimates (length + lexical band), not CEFR annotations
- Team passages (A1–B1) are drafts awaiting teacher review

## Recommendations
- Add graded MSA reading passages with teacher-written questions for B1–C2
- Have a teacher review the 12 team passages and promote them to `approved`
