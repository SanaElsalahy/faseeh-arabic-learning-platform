# Vocabulary Agent — evaluation report

**Purpose.** Teach words with English meanings, usage and examples; track known and unknown words; spaced-repetition practice; vocabulary mastery.

## Implemented functionality
- 210 entries from Wiktionary (Kaikki): lemma with diacritics, part of speech, romanization, glosses
- Only words with one dictionary lemma, corpus evidence in BAREC, and a gloss verified against a Tatoeba translation containing the word; that sentence is the example
- Practice: recognise (4 choices), Arabic → English (listed alternatives such as 'to write' → 'write'), English → Arabic
- Study card (lesson) reveals word + meaning + example explicitly
- Spaced repetition: due words served first; interval doubles to 30 days; 3 correct in a row = known
- Search over Arabic (unvowelled or vowelled) and English

## Data used
Kaikki/Wiktionary (210) + Tatoeba examples.

## CEFR coverage (approved records)
| A1 | A2 | B1 | B2 | C1 | C2 |
|---|---|---|---|---|---|
| 40 | 40 | 40 | 40 | 40 | 10 |

## Test cases
- tests/test_agents.py::TestVocabularyGrammar (three practice forms, no answer in en→ar item, search, due words first)
- tests/test_database.py (vocabulary persistence and status)

## Results and metrics
All pass. Benchmark verdict accuracy 1.0; leak check passes after removing examples/lemmas from recall items.

## Known failures
Fixed during evaluation: example sentences and lemmas exposed the answer (269 leaks) — removed.

## Limitations
- Levels are corpus-evidence estimates, not a CEFR word list (KELLY/AVP could not be licensed)
- Glosses are dictionary senses, not learner-graded definitions; C2 has 10 entries
- Some glosses are rare senses of common words

## Recommendations
- Obtain a licensed CEFR word list (KELLY or AVP) and use it as `source_label` level basis
- Teacher review of the 210 glosses
