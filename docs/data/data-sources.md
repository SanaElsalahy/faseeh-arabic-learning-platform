# Data sources

Machine-readable version: [`app/data/learning_content/manifests/sources.json`](../../app/data/learning_content/manifests/sources.json)
(the importers' licence gate reads it). Licences were checked on the official pages on
**2026-11-11**. "Imported" counts are records in the committed approved content.

| Dataset | Publisher | Purpose | Variety | English | CEFR labels | Licence | Redistribution | Status | Imported |
|---|---|---|---|---|---|---|---|---|---|
| [Tatoeba EN-AR](https://huggingface.co/datasets/ymoslem/Tatoeba-EN-AR) | Tatoeba contributors / OPUS | parallel sentences | mostly MSA (dialect screened out) | yes | none (estimated) | CC BY 2.0 FR | allowed | **imported** | 156 (101 reading, 55 writing) |
| [BAREC sentence corpus](https://huggingface.co/datasets/CAMeL-Lab/BAREC-Shared-Task-2025-sent) | CAMeL Lab, NYU Abu Dhabi | 19-level readability | MSA + classical (filtered) | no | no — readability mapped to a band by team convention | CC BY-SA 4.0 | allowed | **imported** | 80 speaking read-aloud + 27,789-word lexicon |
| [Nahw Arabic Tashkeel Speech](https://huggingface.co/datasets/NahwAI/arabic-tashkeel-speech) | Nahw.ai | diacritized sentences read by native speakers | standard Arabic | no | none (estimated) | CC BY 4.0 | allowed | **imported** | 135 (45 listening, 45 dictation, 45 repeat-after-audio) + 45 clips |
| [Arabic Speech Corpus](https://en.arabicspeechcorpus.com/) | Nawar Halabi (University of Southampton) | studio MSA speech, one professional voice | MSA | no | none (estimated; long sentences = C2) | CC BY 4.0 | allowed | **imported** | 74 (66 listening, 8 dictation) + 66 clips |
| [TyDi QA (Arabic)](https://huggingface.co/datasets/google-research-datasets/tydiqa) | Google Research | QA over Wikipedia passages | MSA | no | none (estimated, floor B2) | Apache-2.0; passages Wikipedia CC BY-SA | allowed | **imported** | 38 reading comprehension |
| [Kaikki Arabic](https://kaikki.org/dictionary/Arabic/) | Wiktextract / Wiktionary contributors | dictionary glosses | MSA/Classical lemmas | glosses | none (estimated from BAREC evidence) | CC BY-SA 4.0 / GFDL | allowed | **imported** | 239 (182 vocabulary, 57 word-meaning) |
| Faseeh team content | project team | grammar, prompts, scenarios, beginner passages | MSA | yes | curriculum design (justified) | CC BY-SA 4.0 | allowed | **imported (team_draft)** | 107 (24 grammar, 36 reading, 29 free writing, 18 speaking scenarios) |
| [FLEURS ar_eg](https://huggingface.co/datasets/google/fleurs) | Google Research | speech benchmark | MSA sentences read by Egyptian speakers | parallel | none | CC BY 4.0 | allowed | **not used** (part of the clips have an Egyptian accent) | 0 |
| [ArabiaWikiReading](https://huggingface.co/datasets/ealbilali/ArabiaWikiReading) | HF user "ealbilali" | passage + property label | MSA | no | none | **none stated** | unverified | **rejected** (licence) | 0 |
| [UD Arabic-PADT](https://universaldependencies.org/treebanks/ar_padt/index.html) | Charles University / UD | treebank | MSA newswire | no | none | CC BY-NC-SA 3.0 | non-commercial | **rejected** (non-commercial) | 0 |
| [KELLY Arabic](https://sourceforge.net/projects/kelly/) | KELLY project | CEFR word list | MSA | partial | yes | unverified (files page returned 404) | unverified | not available | 0 |
| Arabic Vocabulary Profile | — | CEFR vocabulary | MSA | ? | reported | not located | unverified | not available | 0 |
| [Mozilla Common Voice](https://commonvoice.mozilla.org/) | Mozilla | crowd speech | MSA sentences; only voice-checked speakers | no | none | CC0 | allowed | **imported** (22 voice-checked speakers) | 56 (40 listening, 16 dictation) + 40 clips |
| [CAMeL Tools](https://github.com/CAMeL-Lab/camel_tools) | CAMeL Lab | NLP toolkit | MSA + dialects | — | — | MIT (code) | n/a | used as a library (morphology `calima-msa-r13`, not redistributed) | — |
| Arabic MSA 25K (Saudi male) | unknown | speech | claimed MSA | — | — | not located | unverified | not available | 0 |
| ArabicText-Large / Arabic NQ | unknown | text / QA | unknown | — | — | ids never confirmed | unverified | not available | 0 |

## Key decisions

- **No invented CEFR labels.** Every record has `level_basis`: `source_readability` (BAREC expert
  level mapped by convention 1–3 A1 … 16–19 C2), `estimated` (length + BAREC-derived lexical band,
  see `app/content/leveling.py`), or `curriculum_design` (team items with a written justification).
- **Dialect screening.** Imported text with unambiguous dialect function words (مش، عايز، شو، وين…)
  is quarantined.
- **Listening audio: human recordings only.** Nahw.ai and voice-checked Common Voice speakers
  cover A1–B2; the Arabic Speech Corpus studio voice covers B1–C1, and its long sentences
  (16 s or more at natural speed) are the C2 items. Each item says who is speaking
  (`speaker_note`). Synthetic voices are not used (the team rejected them: they sound synthetic).
  Every clip was checked against its transcript with Whisper (`manifests/clip_review.json`).
- **No restricted data committed.** Raw corpora, full pipeline outputs and audio downloads stay in
  git-ignored `scripts/data_pipeline/data/` and `/data/`. Sources whose licence does not allow
  sharing are not imported at all.

## Attribution

Tatoeba (https://tatoeba.org), CC BY 2.0 FR, via OPUS (Tiedemann 2012) · BAREC corpus, CAMeL Lab
NYU Abu Dhabi (Elmadani, Habash, Taha-Thomure 2025), CC BY-SA 4.0 · Nahw Arabic Tashkeel Speech
Dataset, Nahw.ai (2026), CC BY 4.0 · TyDi QA (Clark et al. 2020), Apache-2.0, passages from Arabic
Wikipedia CC BY-SA · English Wiktionary contributors, CC BY-SA 4.0 / GFDL, extracted with
Wiktextract (Ylonen, LREC 2022), https://kaikki.org · Arabic Speech Corpus, Nawar Halabi (www.arabicspeechcorpus.com), CC BY 4.0 ·
Mozilla Common Voice 18, CC0 · CAMeL Tools (Obeid et al. 2020), MIT.
Because BAREC, Wikipedia and Wiktionary are share-alike, the derived approved content is
distributed under compatible terms (CC BY-SA 4.0).

## How the speech sources were chosen

The November 2026 review that replaced FLEURS, with the voice and topic checks for every candidate
source, is in [audio-source-review.md](audio-source-review.md).
