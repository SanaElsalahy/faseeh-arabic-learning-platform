# Data review scripts

Scripts behind [docs/data-review](../../docs/data-review/README.md). They download public data from
Hugging Face, archive.org, Google Drive (Iraqi TTS corpus) and tanzil.net, so they need internet
access. Nothing is written into the app's content folders.

Run from the repository root with the project virtual environment. `WORK` is any scratch folder
outside the repo (clips and caches go there):

```powershell
$WORK = "$env:TEMP\faseeh-data-review"
python scripts/data_review/survey_levels.py "$WORK\survey"     # round 1: level counts + samples
python scripts/data_review/screen_sources.py "$WORK"           # topic filter, levels, evaluation clips
python scripts/data_review/voice_check.py "$WORK\vc_results_b.json" "$WORK\vc_items2.json"
python scripts/data_review/aggregate.py "$WORK"                # per-speaker pass/fail, review samples
python scripts/data_review/build_review.py "$WORK" "$WORK\review.html" app/data/learning_content/audio/fleurs
```

`voice_check.py` downloads the accent model (about 1.2 GB) on first use and takes roughly 5–8 s per
clip on a CPU. `aggregate.py` reads `vc_results_a.json` / `vc_results_b.json` (single-speaker and
multi-speaker runs) and optionally `vc_results1.json` (FLEURS control clips).

Extra packages beyond `requirements.txt`: `transformers`, `torch`, `fsspec`, `pyarrow`,
`datasets` (already present in the project venv).
