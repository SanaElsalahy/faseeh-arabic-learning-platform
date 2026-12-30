# MSA listening and writing data review (November 2026)

**Outcome:** listening uses only human recordings from three sources: the Arabic Speech Corpus,
Nahw.ai and voice-checked Common Voice speakers (151 listening items and 69 dictation items,
A1–C2). FLEURS is retired. Two sources approved in this review were dropped afterwards: the Iraqi
corpus voice sounded synthetic in the team's listening check, and the Kalila wa Dimna recordings
did not match the book text closely enough. Importer: `app/data/importers/msa_speech_importers.py`;
approved voices: `app/data/learning_content/manifests/speaker_screening.json`; topic filter for
every source: `app/content/topic_filter.py`.

**Why:** the FLEURS clips now used for B1–C2 listening are MSA sentences read with an Egyptian
accent. The team asked for recordings that are clearly MSA, have a clear and neutral voice, avoid
religious and political topics, and cover A1–C2 (levels may come from different datasets).

The two review rounds (a first survey including Saudi sources, then neutral topics with voice
checks) were presented to the team as HTML pages with audio samples; round 2 was approved and
imported on 24 Nov 2026. The decisions are recorded below and in the manifests.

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

## Final level coverage (listening items)

| Level | Sources |
|---|---|
| A1 | Common Voice 13 + Nahw.ai 5 |
| A2 | Nahw.ai 20 + Common Voice 10 |
| B1 | Nahw.ai 20 + Arabic Speech Corpus 14 + Common Voice 14 |
| B2 | Arabic Speech Corpus 16 + Common Voice 3 |
| C1 | Arabic Speech Corpus 16 |
| C2 | Arabic Speech Corpus 20 (long sentences, 16 s or more at natural speed) |

Writing uses the same recordings for dictation at A1–B2 (69 items).

## Saudi sources (تعليم الجاليات and institutes)

العربية بين يديك (Arabic for All), KSGAAL's Ahlan wa Sahlan and Falak platforms, the Arabic
Learner Corpus and the KSU speech databases all have relevant material, but none publishes a licence
that allows reuse in Faseeh. Each needs a permission request or a paid licence. Details in round 1.

## Decisions made

1. Approved after listening: Arabic Speech Corpus, Nahw.ai (4 speakers), Common Voice (22 speakers).
2. C2: long single sentences from the Arabic Speech Corpus studio voice (not Kalila wa Dimna or joined passages).
3. Pass marks kept at 80% MSA and 75% clarity.

## Files

- `app/data/learning_content/manifests/speaker_screening.json`: approved voices and their scores
- `app/data/learning_content/manifests/import_manifest.json`: what each import accepted and rejected
- `app/data/importers/msa_speech_importers.py`: the importer that applies these decisions
