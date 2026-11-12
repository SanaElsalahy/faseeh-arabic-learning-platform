# Data architecture

Static learning content and learner progress are kept strictly apart:

| | Static content | Learner progress |
|---|---|---|
| Location | `app/data/learning_content/` (committed) | `var/faseeh_learners.sqlite3` (git-ignored) |
| Written by | importers (`python -m app.data.importers.cli import`) | the running app (Progress agent) |
| Read by | `ContentStore` (read-only, validated on load) | `SharedMemory` / `LearnerRepository` |

## Content layout

```
app/data/learning_content/
  README.md
  schema/                 JSON Schema per skill + common (generated from the Pydantic models)
  raw/team/               team-authored JSON (grammar, writing prompts, speaking scenarios, passages)
  processed/              APPROVED, learner-facing JSONL — one file per skill
    reading.jsonl writing.jsonl listening.jsonl speaking.jsonl vocabulary.jsonl grammar.jsonl
    lexicon_bands.tsv     27,789 words -> band (BAREC-derived evidence for level estimates)
    experimental/         FLEURS accent-exposure metadata (outside the curriculum)
  audio/nahwai/           26 approved WAV clips referenced by records
  manifests/
    sources.json          dataset inventory + licence gate
    import_manifest.json  last import: counts, sha256 per file, per-importer report
  quarantine/             rejected records with reasons (no text for non-redistributable sources)
```

## Unified schema (`app/content/models.py`)

Common fields on every record: `id`, `skill`, `level`, `level_basis`, `level_note`, `language`
(`ar`), `variety` (`MSA`), `title`, `task`, `content`, `english_translation`, `vocabulary`,
`source`, `source_id`, `license`, `attribution`, `review_status` (`approved` | `team_draft`;
`quarantined` cannot be stored), `created_at`. Skill models add:

| Skill | Tasks | Extra fields |
|---|---|---|
| reading | word_meaning, read_sentence, read_passage, comprehension | text_type, topic, questions[{question, answer, accepted_answers, choices, explanation}] |
| writing | translate_to_arabic, dictation, free_writing, sentence_construction | prompt, objective, reference_answers, rubric, grammar/vocabulary targets, min_words, audio |
| listening | listen_and_choose, listen_and_answer | audio, duration_seconds, speaker (anonymised), audio_kind, questions |
| speaking | read_aloud, repeat_after_audio, scenario | prompt, scenario, expected_elements, rubric, language_objectives, reference_audio |
| vocabulary | vocabulary_entry | lemma, glosses, part_of_speech, romanization, example{arabic, english, source}, frequency |
| grammar | grammar_topic | topic, explanation_en/ar, rules, examples, exceptions, exercises, cefr_justification |

Validators enforce: Arabic script in `content`, answer ∈ choices, unique choices, task-specific
requirements (dictation needs audio and a reference, free writing needs a rubric, scenario needs
rubric and expected elements, grammar needs ≥2 examples and ≥2 exercises).

## Coverage (approved records)

| skill | A1 | A2 | B1 | B2 | C1 | C2 | total |
|---|---|---|---|---|---|---|---|
| reading | 34 | 34 | 34 | 45 | 45 | 25 | 217 |
| writing | 19 | 23 | 23 | 13 | 13 | 3 | 94 |
| listening | 6 | 10 | 10 | 8 | 8 | 8 | 50 |
| speaking | 23 | 27 | 27 | 17 | 17 | 17 | 128 |
| vocabulary | 40 | 40 | 40 | 40 | 40 | 10 | 210 |
| grammar | 2 | 2 | 2 | 2 | 2 | 2 | 12 |

Every skill has content at every level; C2 writing (3) and vocabulary (10), A1 listening (6) and
grammar (2 topics × 4 exercises per level) are thin — see the backlog in the handover.

## Arabic text normalization (`app/services/arabic_text.py`)

Three views, original text never mutated:

| Profile | Used for | Changes |
|---|---|---|
| `display_text` | showing text | NFC, presentation forms → letters, invisible bidi chars removed, tatweel removed, whitespace |
| `comparison_text` / `normalize_answer` | grading typed answers | + diacritics removed, hamza on alef folded (أ إ آ ٱ → ا; set `ANSWER_HAMZA_STRICT=true` to keep), Arabic-Indic digits → ASCII, punctuation removed, Latin casefold. **ة/ه, ى/ي, ؤ, ئ are kept** |
| `search_text` | lookup and indexing only | + all hamza seats, ة→ه, ى→ي |
| speech profile | WER/CER only | same as search (ASR spelling noise) |

`matches_any(answer, accepted)` returns `exact` / `normalized` / `None`; alternatives must be
listed explicitly. There is no fuzzy matching anywhere.
