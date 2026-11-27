# MSA listening and writing data review (November 2026)

**Status:** approved by the team and imported (24 Nov 2026). Listening now uses only these human
recordings (177 items, A1–C2); FLEURS is retired. Importers: `app/data/importers/msa_speech_importers.py`
and `kalila_importer.py`; approved voices: `app/data/learning_content/manifests/speaker_screening.json`;
topic filter for every source: `app/content/topic_filter.py`. Kalila wa Dimna currently contributes
2 passages (3 of its 8 approved chapters are transcribed so far; re-run the import with `--online`
to transcribe the rest).

**Why:** the FLEURS clips now used for B1–C2 listening are MSA sentences read with an Egyptian
accent. The team asked for recordings that are clearly MSA, have a clear and neutral voice, avoid
religious and political topics, and cover A1–C2 (levels may come from different datasets).

The review pages embed audio samples. GitHub shows them as code, so download the file and open it
in a browser to listen:

- [msa-sources-round2.html](msa-sources-round2.html): neutral topics, voice-checked (approved and imported, 24 Nov 2026)
- [msa-sources-round1.html](msa-sources-round1.html): first survey, including Saudi sources

## How each recording was checked

1. **Topic.** A sentence is removed if it contains religious or political vocabulary, or shares
   any three-word phrase with the Qur'an (Tanzil text) or with the classical religious book used by
   ClArTTS. Automatic, so it errs on the side of removing too much; final items still get a quick
   human read.
2. **Level.** Faseeh's own estimator (`app/content/leveling.py`: sentence length plus BAREC-derived
   word difficulty). Single sentences rarely reach C2, so C2 uses joined passages.
3. **Voice.** Each speaker passes only if the median of their clips (3 s or longer) scores
   **≥ 80% MSA** on an Arabic accent model
   ([badrex/mms-300m-arabic-dialect-identifier](https://huggingface.co/badrex/mms-300m-arabic-dialect-identifier):
   MSA, Egyptian, Gulf, Levantine, Maghrebi) and **≥ 75% clarity** (mean Whisper word confidence).
   Control: 2 of 5 current FLEURS clips were flagged Egyptian.

## Results (round 2)

| Source | Licence | Voices that pass | Median MSA / clarity | Neutral sentences | Main levels |
|---|---|---|---|---|---|
| [Arabic Speech Corpus](https://en.arabicspeechcorpus.com/) | CC BY 4.0 | 1 of 1 studio voice | 99.7% / 90% | 764 | B1–C1 |
| [Iraqi TTS Corpus](https://github.com/hayderkharrufa/iraqi-dialect-tts-corpus), MSA folder only | CC BY 4.0 | 1 of 1 studio voice | 99.2% / 90% | 1,590 | A2–C1 |
| [Common Voice 18](https://commonvoice.mozilla.org/ar) | CC0 | 22 of 40 most active speakers | 95.5% / 82% | 16,066* | A1–B1 |
| [Nahw.ai](https://huggingface.co/datasets/NahwAI/arabic-tashkeel-speech) | CC BY 4.0 | 4 of 7 speakers | 97.7% / 89% | 144 | A1–B1 |
| [Kalila wa Dimna](https://archive.org/details/kalilawadimna_2608_librivox) (LibriVox) | Public domain | 8 of 26 chapters | 49% / 79% | passages | C1–C2 |

\* Counted before the voice check; only sentences recorded by passing speakers would be used.

Topic filter: 11,650 sentences removed in total (Common Voice alone: 10,927 religious, 354 political).

Dropped: **ClArTTS** (religious book), **FLEURS** (Egyptian accent on part of the clips),
**Tabai al-Istibdad** (LibriVox political treatise).

## Proposed level coverage

| Level | Sources |
|---|---|
| A1 | Common Voice (passing speakers) + Nahw.ai. Volunteer voices only; no studio A1 material |
| A2 | Iraqi MSA + Common Voice + Nahw.ai + Arabic Speech Corpus |
| B1 | Iraqi MSA + Arabic Speech Corpus + Common Voice |
| B2 | Arabic Speech Corpus + Iraqi MSA + Common Voice |
| C1 | Arabic Speech Corpus + Iraqi MSA (long sentences, joined pairs) |
| C2 | Joined Iraqi news passages (3–5 sentences, about 400) and/or Kalila wa Dimna |

Writing gets MSA dictation at every level from the same recordings.

## Saudi sources (تعليم الجاليات and institutes)

العربية بين يديك (Arabic for All), KSGAAL's Ahlan wa Sahlan and Falak platforms, the Arabic
Learner Corpus and the KSU speech databases all have relevant material, but none publishes a licence
that allows reuse in Faseeh. Each needs a permission request or a paid licence. Details in round 1.

## Decisions needed

1. Approve the remaining sources after listening.
2. C2: Kalila wa Dimna (classical fables), joined modern news passages, or both?
3. Keep the pass marks (80% MSA, 75% clarity) or make them stricter?

## Files

- `results/screen_pool.json`: per-source topic-filter and level counts
- `results/aggregate.json`: per-speaker voice scores, pass/fail, sample list
- `results/level_survey_round1.json`: round 1 level counts
- `../../scripts/data_review/`: the scripts that produced these results (see its README)
