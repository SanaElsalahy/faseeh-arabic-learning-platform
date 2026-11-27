"""Kaikki.org / English Wiktionary (CC BY-SA 4.0, GFDL): vocabulary entries with English glosses.

Only lemma entries are used (inflected-form entries merely point to a lemma), only words that
also have corpus evidence in the BAREC-derived lexicon, only words with a single dictionary lemma
for their unvowelled spelling, and only glosses whose English wording appears in the translation
of a Tatoeba sentence containing the word, so the gloss shown is not a guess between homographs.
The band comes from that corpus evidence and is labelled as an estimate: Wiktionary carries no
CEFR information and none is invented here.
"""

from __future__ import annotations

import json
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Iterable, Optional

from app.content.glosses import clearly_different, gloss_alternatives
from app.content.leveling import CEFR_LEVELS, LEXICON_FILENAME, arabic_tokens
from app.content.models import ContentRecord, LevelBasis
from app.data.importers.base import (BaseImporter, RawSourceUnavailable, load_hf_dataset,
                                     stable_id, stable_shuffle)
from app.services.arabic_text import (ARABIC_LETTER, COMPARISON_STRICT, dialect_markers,
                                      normalize)

RAW_RELATIVE = Path("raw") / "kaikki" / "kaikki.org-dictionary-Arabic.jsonl"
PER_LEVEL = 40
WORD_MEANING_PER_LEVEL = 10
POS_LABELS = {"noun": "noun", "verb": "verb", "adj": "adjective", "adv": "adverb",
              "prep": "preposition", "pron": "pronoun", "conj": "conjunction",
              "particle": "particle", "num": "numeral", "det": "determiner", "intj": "interjection"}
SKIP_TAGS = {"form-of", "alt-of", "obsolete", "archaic", "vulgar", "no-gloss", "rare", "dated",
             "derogatory", "slang", "historical", "abbreviation", "misspelling", "poetic"}


def _key(text: str) -> str:
    return normalize(text, COMPARISON_STRICT)


class KaikkiImporter(BaseImporter):
    name = "kaikki"
    source = "kaikki"

    def lexicon_counts(self) -> dict[str, tuple[int, int]]:
        path = self.ctx.content_root / "processed" / LEXICON_FILENAME
        counts: dict[str, tuple[int, int]] = {}
        if path.is_file():
            for line in path.read_text(encoding="utf-8").splitlines():
                parts = line.split("\t")
                if not line.startswith("#") and len(parts) >= 3:
                    counts[parts[0]] = (CEFR_LEVELS.index(parts[1]), int(parts[2]))
        return counts

    def entries(self, wanted: set[str]) -> dict[str, list[dict[str, Any]]]:
        path = self.ctx.pipeline_dir.parent / RAW_RELATIVE
        if not path.is_file():
            raise RawSourceUnavailable(f"{path} not found (download from kaikki.org)")
        self.report.raw_location = "kaikki.org-dictionary-Arabic.jsonl (local raw download)"
        found: dict[str, list[dict[str, Any]]] = defaultdict(list)
        with path.open(encoding="utf-8") as handle:
            for line in handle:
                if '"lang_code": "ar"' not in line:
                    continue
                self.report.read += 1
                entry = json.loads(line)
                pos = entry.get("pos")
                if pos not in POS_LABELS:
                    continue
                canonical = next((f["form"] for f in entry.get("forms", [])
                                  if "canonical" in f.get("tags", [])), entry.get("word", ""))
                key = _key(canonical)
                if key not in wanted or " " in key:
                    continue
                glosses = []
                for sense in entry.get("senses", []):
                    if sense.get("form_of") or sense.get("alt_of") \
                            or SKIP_TAGS.intersection(sense.get("tags", [])):
                        continue
                    for gloss in sense.get("glosses", [])[:1]:
                        gloss = gloss.strip().rstrip(".")
                        if gloss and len(gloss) <= 70 and gloss not in glosses \
                                and not ARABIC_LETTER.search(gloss):
                            glosses.append(gloss)
                if not glosses:
                    continue
                roman = next((f["form"] for f in entry.get("forms", [])
                              if "romanization" in f.get("tags", [])), None)
                found[key].append({"lemma": canonical, "pos": POS_LABELS[pos], "glosses": glosses[:3],
                                   "roman": roman})
        return found

    def parallel_index(self) -> dict[str, list[tuple[str, str]]]:
        """word -> short Tatoeba sentence pairs containing it (used to verify glosses)."""
        split = load_hf_dataset("ymoslem/Tatoeba-EN-AR", offline=self.ctx.hf_offline)["train"]
        index: dict[str, list[tuple[str, str]]] = defaultdict(list)
        for arabic, english in zip(split["Arabic"], split["English"]):
            tokens = arabic_tokens(arabic)
            if not 2 <= len(tokens) <= 12 or re.search(r"[A-Za-z]", arabic) or dialect_markers(arabic):
                continue
            pair = (self.clean(arabic), english.strip())
            for token in set(tokens):
                index[token].append(pair)
        for pairs in index.values():
            pairs.sort(key=lambda pair: (len(pair[0]), pair[0]))
        return index

    @staticmethod
    def supported_gloss(glosses: list[str], pairs: list[tuple[str, str]]
                        ) -> Optional[tuple[str, tuple[str, str]]]:
        """First gloss whose English wording appears in the translation of a sentence with the word.

        This is the automatic check that the dictionary sense matches how the word is actually
        used: a homograph's unrelated sense finds no supporting translation and is dropped.
        """
        for gloss in glosses:
            for wording in [gloss, *gloss_alternatives(gloss)]:
                head = wording.strip().lower()
                if len(head) < 2 or len(head.split()) > 3:
                    continue
                pattern = re.compile(rf"(?<![a-z]){re.escape(head)}(s|es|d|ed|ing)?(?![a-z])", re.I)
                for pair in pairs[:60]:
                    if pattern.search(pair[1]):
                        return gloss, pair
        return None

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        counts = self.lexicon_counts()
        if not counts:
            raise RawSourceUnavailable("lexicon_bands.tsv is missing; run the BAREC importer first")
        tatoeba = self.ctx.sources.get("tatoeba", {})
        if tatoeba.get("redistribution") != "allowed":
            raise RawSourceUnavailable("Tatoeba is required to verify glosses")
        parallel = self.parallel_index()
        found = self.entries(set(counts) & set(parallel))

        by_level: dict[str, list[dict]] = defaultdict(list)
        for key, items in found.items():
            if len({i["lemma"] for i in items}) != 1:
                self.report.skipped["ambiguous_homograph"] += 1
                continue
            glosses = list(dict.fromkeys(g for i in items for g in i["glosses"]))
            supported = self.supported_gloss(glosses, parallel[key])
            if supported is None:
                self.report.skipped["gloss_not_supported_by_parallel_text"] += 1
                continue
            gloss, pair = supported
            band, count = counts[key]
            ordered = [gloss, *[g for g in glosses if g != gloss]][:3]
            by_level[CEFR_LEVELS[band]].append({**items[0], "word": key, "count": count,
                                                "glosses": ordered, "example": pair})
        for level in CEFR_LEVELS:
            pool = sorted(by_level.get(level, []), key=lambda i: (-i["count"], i["word"]))
            chosen = []
            for item in pool:
                if len(chosen) >= PER_LEVEL:
                    break
                if self.screen_arabic(item["word"], item["word"], min_ratio=1.0):
                    chosen.append(item)
            gloss_pool = [i["glosses"][0] for i in chosen]
            for index, item in enumerate(stable_shuffle(chosen, f"kaikki:{level}")):
                yield self.accept(self._vocabulary(item, level, item["example"], tatoeba))
                if index < WORD_MEANING_PER_LEVEL:
                    others = [g for g in gloss_pool if g not in item["glosses"] and clearly_different(g, item["glosses"])]
                    distractors = stable_shuffle(others, item["word"])[:2]
                    yield self.accept(self._word_meaning(item, level, distractors))

    def _note(self, item: dict) -> str:
        return (f"estimated from corpus evidence: the word occurs in {item['count']} BAREC "
                "sentences; band = lowest readability level at which it is attested 3+ times. "
                "Gloss verified against a parallel Tatoeba sentence. Not a CEFR word-list label")

    def _vocabulary(self, item: dict, level: str, example: Optional[tuple[str, str]],
                    tatoeba: dict) -> dict:
        record = {**self.base_fields(), "id": f"vocabulary:{stable_id('kk', item['lemma'])}",
                  "skill": "vocabulary", "task": "vocabulary_entry", "level": level,
                  "level_basis": LevelBasis.estimated.value, "level_note": self._note(item),
                  "content": item["word"], "lemma": item["lemma"],
                  "english_translation": item["glosses"][0], "glosses": item["glosses"],
                  "part_of_speech": item["pos"], "romanization": item["roman"],
                  "frequency": {"barec_sentence_count": item["count"]},
                  "source_id": item["lemma"]}
        if example and tatoeba.get("redistribution") == "allowed":
            record["example"] = {"arabic": example[0], "english": example[1], "source": "tatoeba"}
            record["attribution"] += f"; example sentence: {tatoeba['attribution']}"
        return record

    def _word_meaning(self, item: dict, level: str, distractors: list[str]) -> dict:
        gloss = item["glosses"][0]
        accepted = list(dict.fromkeys([*item["glosses"][1:], *gloss_alternatives(gloss)]))
        question = {"question": "What does this Arabic word mean in English?", "answer": gloss,
                    "accepted_answers": accepted}
        if len(distractors) == 2:
            question["choices"] = sorted([gloss, *distractors])
        return {**self.base_fields(), "id": f"reading:{stable_id('kk', item['lemma'])}",
                "skill": "reading", "task": "word_meaning", "text_type": "word", "level": level,
                "level_basis": LevelBasis.estimated.value, "level_note": self._note(item),
                "content": item["lemma"], "english_translation": gloss, "questions": [question],
                "source_id": item["lemma"]}
