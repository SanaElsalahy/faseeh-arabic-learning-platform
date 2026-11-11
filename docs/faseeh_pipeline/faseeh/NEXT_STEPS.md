# Faseeh data pipeline: run order and next steps

## 1. New record format

Every converter writes the same small record. Empty fields are left out.

```json
{
  "id": "tt_ar_3f9a1c22de",
  "level": "A1",
  "type": "sentence",
  "task": "translate_to_arabic",
  "arabic": "أنا أحب القراءة",
  "english": "I love reading",
  "audio": "audio/common_voice/a.mp3",
  "source": "Common Voice + CoVoST 2"
}
```

Removed: license, tested/approved flags, review notes, null fields.
Passages now have real `question` and `answer` fields (before they were packed into `english`).
Each output is written twice: `name.jsonl` for the agents and `name.json` (indented) for you to read.

## 2. Run order

```
# A. Words
python convert_kelly.py --inspect      # check column names, then run without --inspect
python convert_avp.py
python convert_camel_frequency.py
python convert_kaikki.py               # needs KELLY/AVP done first

# B. Sentences and passages
python convert_tatoeba.py
python convert_barec.py
python convert_common_voice.py ; python add_covost_english.py
python convert_nahwai.py
python convert_wikireading.py
python convert_artydiqa.py
python convert_padt.py
python convert_team_prompts.py

# C. Optional / gated
python convert_zaebuc.py               # needs access approval
python convert_arabictext.py --dataset <exact-hf-id>
python convert_fleurs.py --accept-dialect

# D. Audio for text-only records (Azure TTS, start small)
python generate_tts_audio.py --records ../data/processed/sentences_barec.jsonl --levels B2 C1 C2 --limit 20

# E. Final six files for the agents
python build_skill_files.py
```

Always run `--inspect` first on Hugging Face datasets: I could not reach them from here, so their column names are detected, not confirmed.

## 3. Things that do not work as-is

- **FLEURS Arabic** is Egyptian dialect, not MSA. Script refuses without `--accept-dialect` and labels records `variety`.
- **Azure TTS** is a paid service, not a dataset. It only produces audio.
- **ArabicText-Large / Arabic Natural Questions**: exact dataset ids were never confirmed, so `--dataset` is required.
- **ZAEBUC\*** is access-gated and holds learner essays. It goes to `learner_examples_zaebuc.jsonl` only (grader examples), never into teaching files.
- **KELLY** is `.xls`; install `xlrd`, or save as CSV first.
- **Common Voice** is not guaranteed MSA. Read a sample before trusting it.
- **Levels are heuristics** for Tatoeba, Common Voice, NahwAI, PADT (by word count), BAREC (mapped from its 19 levels), WikiReading/ArTyDi/ArabicText (fixed C1). The dataset guide says never invent levels, so treat these as "difficulty estimates" and say so in the report.
- Your uploaded `common.py` had no `RAW_DIR`, so `add_covost_english.py` would have crashed. Fixed.

## 4. Steps after the data is converted

1. **Check the data by eye.** Open the `.json` files, read 20 records per file, delete bad sources.
2. **Build the six files** (`build_skill_files.py`) and look at the counts per level. Holes (for example no C2 listening) show what still needs content.
3. **Add a loader + schema check** in the project: one Pydantic `Record` model, load `skills/*.jsonl`, reject bad lines. This is also the "will the model accept the format" test.
4. **Build ONE agent first: Reading.** Text only, has answer keys, no audio. Test with `reading.jsonl` end to end: Supervisor, Reading agent, Critic.
5. **Retrieval (the "RAG" step).** Start with plain filtering by `level` + `task` + `topic` + `type`. No embeddings. Add embeddings later only if topic matching needs it. Never send `answer` to the learner.
6. **Writing agent.** Same loader. Check typed answers by normalized comparison (`normalize_for_compare`); free-writing prompts get a rubric-based check.
7. **Listening agent.** Play `audio`, ask for the meaning or the transcript.
8. **Speaking agent** (below).
9. **Critic + policy guard** checks each agent's output (already in your architecture). Run the same test set per agent.
10. **Calibrate BKT** and test with a few real learners or a teacher.

## 5. Speaking agent

Whisper listens, Azure TTS speaks. They are two separate jobs.

**Listening to the learner (Whisper):**
1. Learner records audio in the app.
2. Whisper (large-v3, language="ar") turns it into text.
3. Compare that text to the target sentence with `normalize_for_compare`, then compute word and character error rate.
4. Critic checks the result; feedback names the words that differ.
   Whisper only gives text. It does not score pronunciation. Check whether Azure Pronunciation Assessment supports your Arabic locale before promising pronunciation scores (I have not verified this).

**Speaking to the learner (model voice):**
1. Pick the Azure voice: `ar-SA-HamedNeural` (male) or `ar-SA-ZariyahNeural` (female). They are Modern Standard Arabic with a Saudi accent.
2. Pre-generate audio for your sentences with `generate_tts_audio.py` and store the path in `audio`. No live TTS calls needed during lessons.
3. Listen to 20 samples per voice with a native speaker before generating thousands.
4. NahwAI gives fully diacritized human recordings, a good reference for hard words.
