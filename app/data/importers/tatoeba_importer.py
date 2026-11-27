"""Tatoeba EN-AR (CC BY 2.0 FR): parallel sentences for reading and translation practice."""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable, Optional

from app.content.leveling import CEFR_LEVELS, arabic_tokens
from app.content.models import ContentRecord, LevelBasis
from app.data.importers.base import BaseImporter, load_hf_dataset, stable_id, stable_shuffle

DATASET = "ymoslem/Tatoeba-EN-AR"
READING_PER_LEVEL = 20
WRITING_PER_LEVEL = 10
# One prolific contributor's recurring character names dominate the corpus; they are capped by
# skipping those sentences so topics stay varied (a diversity filter, not a quality judgement).
_OVERUSED_NAMES = re.compile(r"(سامي|ليلى|فاضل|زيري|دانية|توم|ماري|يانني|سكورا)")
_LATIN = re.compile(r"[A-Za-z]")


class TatoebaImporter(BaseImporter):
    name = "tatoeba"
    source = "tatoeba"

    def pairs(self) -> list[tuple[str, str]]:
        dataset = load_hf_dataset(DATASET, offline=self.ctx.hf_offline)
        self.report.raw_location = f"Hugging Face cache: {DATASET} (train split)"
        split = dataset["train"]
        return list(zip(split["Arabic"], split["English"]))

    def candidates(self) -> dict[str, list[dict]]:
        by_level: dict[str, list[dict]] = defaultdict(list)
        seen: set[str] = set()
        for arabic_raw, english_raw in self.pairs():
            self.report.read += 1
            arabic, english = self.clean(arabic_raw), (english_raw or "").strip()
            words = len(arabic_tokens(arabic))
            if (not 2 <= words <= 24 or not 3 <= len(english) <= 170 or _LATIN.search(arabic)
                    or _OVERUSED_NAMES.search(arabic) or arabic in seen
                    or "tatoeba" in english.lower() or "تتويبا" in arabic):
                self.report.skipped["length_format_or_repeated_names"] += 1
                continue
            seen.add(arabic)
            estimate = self.ctx.estimator.estimate_sentence(arabic)
            if estimate.known_ratio < 0.6:
                self.report.skipped["low_lexicon_coverage"] += 1
                continue
            # Strict band: the harder of length and vocabulary. Averaging them labelled short
            # sentences with rare words ("What haunts this forest?") as A1.
            level = CEFR_LEVELS[max(estimate.length_band, estimate.lexical_band)]
            by_level[level].append({"arabic": arabic, "english": english,
                                    "note": estimate.note + f"; strict band {level}"})
        return by_level

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        by_level = self.candidates()
        for level in CEFR_LEVELS:
            pool, kept = stable_shuffle(by_level.get(level, []), f"tatoeba:{level}"), []
            for item in pool:
                if len(kept) >= READING_PER_LEVEL + WRITING_PER_LEVEL:
                    break
                if self.screen_arabic(item["arabic"], stable_id("tt", item["arabic"]), min_ratio=0.9):
                    kept.append(item)
            reading, writing = kept[:READING_PER_LEVEL], kept[READING_PER_LEVEL:]
            for item in reading:
                others = [o["english"] for o in reading if o is not item]
                distractors = stable_shuffle(others, item["arabic"])[:2]
                yield self.accept(self._reading(item, level, distractors))
            for item in writing:
                yield self.accept(self._writing(item, level), dedupe_key=item["arabic"])

    def _common(self, item: dict, level: str) -> dict:
        return {**self.base_fields(), "level": level, "level_basis": LevelBasis.estimated.value,
                "level_note": item["note"], "source_id": stable_id("tt", item["arabic"])}

    def _reading(self, item: dict, level: str, distractors: list[str]) -> dict:
        question = {"question": "Choose the English translation of the sentence.",
                    "answer": item["english"]}
        if len(distractors) == 2:
            question["choices"] = sorted([item["english"], *distractors])
        return {**self._common(item, level), "id": f"reading:{stable_id('tt', item['arabic'])}",
                "skill": "reading", "task": "read_sentence", "text_type": "sentence",
                "content": item["arabic"], "english_translation": item["english"],
                "questions": [question]}

    def _writing(self, item: dict, level: str) -> dict:
        return {**self._common(item, level), "id": f"writing:{stable_id('tt', item['arabic'])}",
                "skill": "writing", "task": "translate_to_arabic",
                "prompt": f"Translate into Arabic: {item['english']}",
                "objective": "Render an English sentence in accurate written MSA.",
                "english_translation": item["english"], "reference_answers": [item["arabic"]],
                "rubric": ["Meaning is preserved", "Grammar", "Vocabulary choice", "Spelling"]}
