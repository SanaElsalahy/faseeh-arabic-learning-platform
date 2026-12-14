# Data preparation pipeline

These scripts convert the downloaded public datasets into one simple record format
(`steps/common.py` documents the fields). The app's importers (`app/data/importers/`) then read the
converted files, apply the licence gate, topic filter, level estimate and audio checks, and write
the approved content in `app/data/learning_content/`.

**You do not need this to run the app**: the approved content is already in the repository. Use it
only to rebuild the content from the original datasets.

| Step | What it converts |
|---|---|
| `convert_barec.py` | BAREC readability corpus (sentences + word-level lexicon) |
| `convert_tatoeba.py` | Tatoeba English–Arabic sentence pairs |
| `convert_artydiqa.py` | Arabic TyDi QA passages with questions |
| `convert_kaikki.py` | Wiktionary (Kaikki) Arabic dictionary entries |
| `convert_nahwai.py`, `convert_common_voice.py`, `convert_fleurs.py`, `convert_avp.py`, `add_covost_english.py` | Speech datasets (human recordings) |
| `convert_arabictext.py`, `convert_team_prompts.py` | Team-written texts and writing prompts |
| `convert_kelly.py`, `convert_padt.py`, `convert_wikireading.py` | Sources checked and **rejected** by the licence gate (kept so the rejection is reproducible) |
| `build_skill_files.py` | Groups the converted records by skill and task |

Downloaded and converted data go to `scripts/data_pipeline/data/` (git-ignored, ~1.6 GB). The
importers read it from there; set `DATA_PROCESSED_DIR` in `.env` to use another folder. After
converting, run `python -m app.data.importers.cli import` ([data import guide](../../docs/data/data-import-guide.md)).
