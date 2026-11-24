# Data sources

Machine-readable version: [`app/data/learning_content/manifests/sources.json`](../app/data/learning_content/manifests/sources.json)
(the importers' licence gate reads it). Licences were checked on the official pages on
**2026-11-11**. "Imported" counts are records in the committed approved content.

| Dataset | Publisher | Purpose | Variety | English | CEFR labels | Licence | Redistribution | Status | Imported |
|---|---|---|---|---|---|---|---|---|---|
| [Tatoeba EN-AR](https://huggingface.co/datasets/ymoslem/Tatoeba-EN-AR) | Tatoeba contributors / OPUS | parallel sentences | mostly MSA (dialect screened out) | yes | none (estimated) | CC BY 2.0 FR | allowed | **imported** | 150 (100 reading, 50 writing) |
| [BAREC sentence corpus](https://huggingface.co/datasets/CAMeL-Lab/BAREC-Shared-Task-2025-sent) | CAMeL Lab, NYU Abu Dhabi | 19-level readability | MSA + classical (filtered) | no | no — readability mapped to a band by team convention | CC BY-SA 4.0 | allowed | **imported** | 114 (90 speaking, 24 listening via TTS) + 27,789-word lexicon |
| [Nahw Arabic Tashkeel Speech](https://huggingface.co/datasets/NahwAI/arabic-tashkeel-speech) | Nahw.ai | diacritized sentences read by native speakers | standard Arabic | no | none (estimated) | CC BY 4.0 | allowed | **imported** | 78 (26 listening, 26 dictation, 26 repeat) + 26 WAV clips |
| [TyDi QA (Arabic)](https://huggingface.co/datasets/google-research-datasets/tydiqa) | Google Research | QA over Wikipedia passages | MSA | no | none (estimated, floor B2) | Apache-2.0; passages Wikipedia CC BY-SA | allowed | **imported** | 45 reading comprehension |
| [Kaikki Arabic](https://kaikki.org/dictionary/Arabic/) | Wiktextract / Wiktionary contributors | dictionary glosses | MSA/Classical lemmas | glosses | none (estimated from BAREC evidence) | CC BY-SA 4.0 / GFDL | allowed | **imported** | 270 (210 vocabulary, 60 word-meaning) |
| Faseeh team content | project team | grammar, prompts, scenarios, beginner passages | MSA | yes | curriculum design (justified) | CC BY-SA 4.0 | allowed | **imported (team_draft)** | 54 |
| [FLEURS ar_eg](https://huggingface.co/datasets/google/fleurs) | Google Research | speech benchmark | MSA sentences read by Egyptian speakers | parallel | none | CC BY 4.0 | allowed | listening (human recordings, B1–C2) | 30 text rows in `processed/experimental/` (no audio, not in curriculum) |
| [ArabiaWikiReading](https://huggingface.co/datasets/ealbilali/ArabiaWikiReading) | HF user "ealbilali" | passage + property label | MSA | no | none | **none stated** | unverified | **quarantined** | 0 (42,716 rejected by the licence gate) |
| [UD Arabic-PADT](https://universaldependencies.org/treebanks/ar_padt/index.html) | Charles University / UD | treebank | MSA newswire | no | none | CC BY-NC-SA 3.0 | non-commercial | **quarantined** | 0 (6,075 rejected) |
| [KELLY Arabic](https://sourceforge.net/projects/kelly/) | KELLY project | CEFR word list | MSA | partial | yes | unverified (files page returned 404) | unverified | not available | 0 |
| Arabic Vocabulary Profile | — | CEFR vocabulary | MSA | ? | reported | not located | unverified | not available | 0 |
| [Mozilla Common Voice](https://commonvoice.mozilla.org/) | Mozilla | crowd speech | mixed, not reliably MSA | CoVoST subset (CC BY-NC) | none | CC0 | allowed | not imported (terms gate, variety) | 0 |
| [CAMeL Tools](https://github.com/CAMeL-Lab/camel_tools) | CAMeL Lab | NLP toolkit | MSA + dialects | — | — | MIT (code) | n/a | used as a library (morphology `calima-msa-r13`, not redistributed) | — |
| Arabic MSA 25K (Saudi male) | unknown | speech | claimed MSA | — | — | not located | unverified | not available | 0 |
| ArabicText-Large / Arabic NQ | unknown | text / QA | unknown | — | — | ids never confirmed | unverified | not available | 0 |

## Key decisions

- **No invented CEFR labels.** Every record has `level_basis`: `source_readability` (BAREC expert
  level mapped by convention 1–3 A1 … 16–19 C2), `estimated` (length + BAREC-derived lexical band,
  see `app/content/leveling.py`), or `curriculum_design` (team items with a written justification).
- **Dialect screening.** Imported text with unambiguous dialect function words (مش، عايز، شو، وين…)
  is quarantined.
- **Listening audio: human recordings only.** Nahw.ai (native speakers, fully vowelled MSA) covers
  A1–B1; FLEURS (MSA sentences read by native Egyptian speakers, re-encoded to MP3) covers B1–C2.
  Each item says who is speaking (`speaker_note`). Browser text-to-speech is no longer used for
  listening items (switched off 2026-11-14 at the team's request: it sounded synthetic).
  FLEURS levels are estimated from the text and raised one band for recordings of 14 s or more.
- **No restricted data committed.** Raw corpora, full pipeline outputs and audio downloads stay in
  git-ignored `docs/faseeh_pipeline/faseeh/data/` and `/data/`. Quarantine files for
  non-redistributable sources store ids and reasons only, never text.

## Attribution

Tatoeba (https://tatoeba.org), CC BY 2.0 FR, via OPUS (Tiedemann 2012) · BAREC corpus, CAMeL Lab
NYU Abu Dhabi (Elmadani, Habash, Taha-Thomure 2025), CC BY-SA 4.0 · Nahw Arabic Tashkeel Speech
Dataset, Nahw.ai (2026), CC BY 4.0 · TyDi QA (Clark et al. 2020), Apache-2.0, passages from Arabic
Wikipedia CC BY-SA · English Wiktionary contributors, CC BY-SA 4.0 / GFDL, extracted with
Wiktextract (Ylonen, LREC 2022), https://kaikki.org · CAMeL Tools (Obeid et al. 2020), MIT.
Because BAREC, Wikipedia and Wiktionary are share-alike, the derived approved content is
distributed under compatible terms (CC BY-SA 4.0).

## Proposed replacements for FLEURS (November 2026)

Approved and imported on 24 Nov 2026: Arabic Speech Corpus, Iraqi TTS Corpus (MSA folder), Common
Voice 18 (22 voice-checked speakers), Nahw.ai (4 voice-checked speakers) and Kalila wa Dimna. Every
source, old and new, now passes a religion/politics filter. Details in
[data-review/README.md](data-review/README.md).
