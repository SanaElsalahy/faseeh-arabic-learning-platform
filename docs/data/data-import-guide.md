# Data import guide

## Commands

```powershell
python -m app.data.importers.cli import            # rebuild processed/*.jsonl (HF local cache only)
python -m app.data.importers.cli import --online   # allow Hugging Face downloads
python -m app.data.importers.cli import --only team,nahwai
python -m app.data.importers.cli validate          # schema, licence, ids, audio files
python -m app.data.importers.cli stats             # coverage table
python -m app.data.importers.cli schema            # regenerate schema/*.schema.json
```

Imports are reproducible: fixed seed, ids derived from normalized text, stable ordering. A source
whose raw data is not on your machine **keeps the records it already contributed**, so a teammate
without the corpora can still re-run the import (for example after editing team content).

## Importer order and inputs

| Importer | Input | Output |
|---|---|---|
| `barec` | HF `CAMeL-Lab/BAREC-Shared-Task-2025-sent` | `lexicon_bands.tsv`; speaking read-aloud |
| `tatoeba` | HF `ymoslem/Tatoeba-EN-AR` | reading (translate MC), writing (translate to Arabic) |
| `tydiqa` | pipeline `passages_artydiqa.jsonl` | reading comprehension (B2+) |
| `nahwai` | HF `NahwAI/arabic-tashkeel-speech` | listening, dictation, repeat-after-audio + WAV clips |
| `asc` | Arabic Speech Corpus (cached in `data/raw_cache/asc/`) | listening (B1–C2; long sentences are C2), dictation |
| `common_voice` | Common Voice 18 Arabic, voice-checked speakers (cached in `data/raw_cache/common_voice/`) | listening, dictation |
| `kaikki` | `scripts/data_pipeline/data/raw/kaikki/kaikki.org-dictionary-Arabic.jsonl` + Tatoeba | vocabulary + word meaning |
| `team` | `raw/team/*.json` | grammar, free writing, scenarios, A1–B1 passages (`team_draft`) |

## What every importer does

1. Parse (UTF-8, BOM tolerant), `display_text` normalization.
2. Screen: Arabic-script ratio, dialect markers, length/format filters → `quarantine/`.
3. Estimate or map the level and record the basis and a human-readable `level_note`.
4. Build the record, validate it with the Pydantic model (invalid → quarantine).
5. Licence gate: only sources with `redistribution: "allowed"` in `sources.json` pass.
6. De-duplicate by (skill, task, normalized content).
7. The CLI checks id uniqueness across importers, writes JSONL + manifests, deletes audio clips no
   record references, then runs `validate`.

## Adding team content

Edit `app/data/learning_content/raw/team/*.json` (grammar topics need rules, ≥2 examples, ≥2
exercises with answers in `choices`, and a `cefr_justification`), then:

```powershell
python -m app.data.importers.cli import --only team
python -m pytest -q tests/test_content.py
```

## Adding a new dataset

1. Add an entry to `manifests/sources.json` with the verified licence and `redistribution`.
2. Write `app/data/importers/<name>_importer.py` extending `BaseImporter` (`collect()` yields
   `self.accept(record_dict)`).
3. Register it in `IMPORTERS` in `cli.py`, run `import --only <name>`, then `validate`.
4. Document it in `docs/data/data-sources.md`.
