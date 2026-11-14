"""BAREC (CAMeL Lab, CC BY-SA 4.0): expert sentence-level readability labels.

Two products:

* ``lexicon_bands.tsv`` - word -> band, the lexical evidence behind every estimated level;
* speaking ``read_aloud`` texts and TTS-voiced listening items for the upper levels, both
  carrying the source readability label (``level_basis = source_readability``).
"""

from __future__ import annotations

from collections import defaultdict
from pathlib import Path
from typing import Iterable, Optional

from app.content.leveling import CEFR_LEVELS, LEXICON_FILENAME, arabic_tokens, barec_band
from app.content.models import ContentRecord, LevelBasis
from app.data.importers.base import BaseImporter, load_hf_dataset, stable_shuffle

DATASET = "CAMeL-Lab/BAREC-Shared-Task-2025-sent"
# Sources kept for learner-facing MSA text. Religious and classical-poetry sources, learner
# corpora (they contain learner errors), subtitles and machine-generated text are left out.
LEARNER_SOURCES = {"Emarati Curriculum", "Majed", "Green Library", "Hindawi", "Wikipedia",
                   "WikiNews", "ReadMe++", "Kalima"}
LEXICON_EXCLUDED_SOURCES = {"Arabic Learner Corpus (ALC)", "chatGPT", "Subtitles",
                            "Zayed Arabic-English Bilingual Undergraduate Corpus (ZAEBUC)"}
MIN_WORD_OCCURRENCES = 3
READ_ALOUD_PER_LEVEL = 15
TTS_LISTENING_PER_LEVEL = 8
# Listening uses human recordings only (Nahw.ai, FLEURS); synthetic-voice items are switched off.
TTS_LISTENING_LEVELS: tuple[str, ...] = ()


def build_lexicon(rows: Iterable[dict], out_path: Path) -> int:
    """Write ``word<TAB>band<TAB>count<TAB>attested_level19`` for words seen in >= 3 sentences.

    BAREC annotators label a sentence with the level of its hardest element, so a word that
    occurs in a level-L sentence was judged readable at level L. A word's level is therefore the
    lowest level at which it is attested at least ``MIN_WORD_OCCURRENCES`` times (the third-lowest
    sentence level, which ignores one or two stray annotations).
    """
    levels: dict[str, list[int]] = defaultdict(list)
    for row in rows:
        if row["Source"] in LEXICON_EXCLUDED_SOURCES:
            continue
        level = int(row["Readability_Level_19"])
        for token in set(arabic_tokens(row["Sentence"])):
            levels[token].append(level)
    lines = []
    for word, values in levels.items():
        if len(values) < MIN_WORD_OCCURRENCES or len(word) < 2:
            continue
        values.sort()
        attested = values[MIN_WORD_OCCURRENCES - 1]
        lines.append((word, barec_band(attested), len(values), attested))
    lines.sort(key=lambda item: (CEFR_LEVELS.index(item[1]), -item[2], item[0]))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8", newline="\n") as handle:
        handle.write("# word\tband\tsentence_count\tattested_barec_level19\n"
                     "# Derived from BAREC (CAMeL Lab, CC BY-SA 4.0). Band = lowest readability level at\n"
                     "# which the word occurs in at least 3 sentences, mapped to a CEFR band with the\n"
                     "# Faseeh team convention. Not an official CEFR word list.\n")
        for word, band, count, attested in lines:
            handle.write(f"{word}\t{band}\t{count}\t{attested}\n")
    return len(lines)


class BarecImporter(BaseImporter):
    name = "barec"
    source = "barec"

    def __init__(self, context) -> None:
        super().__init__(context)
        self._rows: Optional[list[dict]] = None

    def rows(self) -> list[dict]:
        if self._rows is None:
            dataset = load_hf_dataset(DATASET, offline=self.ctx.hf_offline)
            self.report.raw_location = f"Hugging Face cache: {DATASET} (train split)"
            columns = ["ID", "Sentence", "Readability_Level", "Readability_Level_19", "Source",
                       "Domain", "Text_Class"]
            self._rows = dataset["train"].select_columns(columns).to_list()
        return self._rows

    def write_lexicon(self) -> int:
        count = build_lexicon(self.rows(), self.ctx.content_root / "processed" / LEXICON_FILENAME)
        self.report.notes.append(f"lexicon_bands.tsv: {count} words with >= {MIN_WORD_OCCURRENCES} "
                                 "sentence occurrences")
        return count

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        by_level: dict[str, list[dict]] = defaultdict(list)
        for row in self.rows():
            self.report.read += 1
            if row["Source"] not in LEARNER_SOURCES:
                self.report.skipped["source_not_selected"] += 1
                continue
            text = self.clean(row["Sentence"])
            words = len(arabic_tokens(text))
            if not 2 <= words <= 22 or any(ch.isdigit() for ch in text) or text.count('"') % 2:
                self.report.skipped["length_or_format"] += 1
                continue
            level = barec_band(int(row["Readability_Level_19"]))
            if level is None:
                continue
            by_level[level].append({**row, "text": text})

        for level in CEFR_LEVELS:
            pool = stable_shuffle(by_level.get(level, []), f"barec:{level}")
            taken = 0
            used: list[dict] = []
            for row in pool:
                if taken >= READ_ALOUD_PER_LEVEL + (TTS_LISTENING_PER_LEVEL
                                                    if level in TTS_LISTENING_LEVELS else 0):
                    break
                if not self.screen_arabic(row["text"], row["ID"], min_ratio=0.9):
                    continue
                used.append(row)
                taken += 1
            for row in used[:READ_ALOUD_PER_LEVEL]:
                yield self.accept(self._read_aloud(row, level))
            if level in TTS_LISTENING_LEVELS:
                tts_rows = used[READ_ALOUD_PER_LEVEL:]
                for index, row in enumerate(tts_rows):
                    distractors = [other["text"] for other in tts_rows if other is not row]
                    distractors = stable_shuffle(distractors, str(row["ID"]))[:2]
                    if len(distractors) == 2:
                        yield self.accept(self._tts_listening(row, level, distractors))

    def _level_note(self, row: dict) -> str:
        return (f"BAREC readability level {row['Readability_Level']} of 19 (expert-annotated; "
                f"source: {row['Source']}, {row['Text_Class']}); mapped to a CEFR band by the "
                "Faseeh convention, not an official alignment")

    def _read_aloud(self, row: dict, level: str) -> dict:
        return {**self.base_fields(), "id": f"speaking:barec_{row['ID']}", "skill": "speaking",
                "task": "read_aloud", "level": level,
                "level_basis": LevelBasis.source_readability.value,
                "level_note": self._level_note(row), "content": row["text"],
                "prompt": "Read the Arabic sentence aloud clearly.",
                "language_objectives": ["accurate oral reading of written MSA"],
                "source_id": str(row["ID"])}

    def _tts_listening(self, row: dict, level: str, distractors: list[str]) -> dict:
        choices = sorted([row["text"], *distractors])
        return {**self.base_fields(), "id": f"listening:barec_{row['ID']}", "skill": "listening",
                "task": "listen_and_choose", "level": level,
                "level_basis": LevelBasis.source_readability.value,
                "level_note": self._level_note(row), "content": row["text"],
                "audio": "tts:browser", "audio_kind": "tts",
                "questions": [{"question": "Which sentence did you hear?", "answer": row["text"],
                               "choices": choices}],
                "source_id": str(row["ID"])}
