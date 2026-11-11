"""TyDi QA Arabic (Apache-2.0; Wikipedia passages): reading comprehension for B2-C2.

Reads the team pipeline output ``passages_artydiqa.jsonl`` (produced by
``docs/faseeh_pipeline/faseeh/scripts/convert_artydiqa.py``), which already holds one
passage + question + answer span per record.
"""

from __future__ import annotations

import re
from collections import defaultdict
from typing import Iterable, Optional

from app.content.leveling import CEFR_LEVELS
from app.content.models import ContentRecord, LevelBasis
from app.data.importers.base import (BaseImporter, RawSourceUnavailable, read_jsonl,
                                     stable_shuffle)
from app.services.arabic_text import comparison_text

PIPELINE_FILE = "passages_artydiqa.jsonl"
PER_LEVEL = 15
MIN_LEVEL_INDEX = CEFR_LEVELS.index("B2")  # encyclopaedic passages are never placed below B2
_LATIN = re.compile(r"[A-Za-z]")


class TydiqaImporter(BaseImporter):
    name = "tydiqa"
    source = "tydiqa"

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        path = self.ctx.pipeline_dir / PIPELINE_FILE
        if not path.is_file():
            raise RawSourceUnavailable(f"{path} not found (run the team pipeline converter first)")
        self.report.raw_location = str(path.relative_to(self.ctx.pipeline_dir.parents[3])
                                       if len(self.ctx.pipeline_dir.parents) > 3 else path)
        by_level: dict[str, list[dict]] = defaultdict(list)
        for row in read_jsonl(path):
            self.report.read += 1
            passage, question = self.clean(row.get("arabic")), self.clean(row.get("question"))
            answer = self.clean(row.get("answer"))
            if (not 200 <= len(passage) <= 700 or not question.endswith("؟")
                    or not 1 <= len(answer.split()) <= 5
                    or comparison_text(answer) not in comparison_text(passage)
                    or len(_LATIN.findall(passage)) > 0.03 * len(passage)
                    or passage.count("(") != passage.count(")")):
                self.report.skipped["length_or_format"] += 1
                continue
            estimate = self.ctx.estimator.estimate_passage(passage)
            index = max(MIN_LEVEL_INDEX, CEFR_LEVELS.index(estimate.level))
            by_level[CEFR_LEVELS[index]].append({
                "id": row["id"], "passage": passage, "question": question, "answer": answer,
                "note": estimate.note + "; encyclopaedic passages are placed at B2 or above"})
        for level in CEFR_LEVELS[MIN_LEVEL_INDEX:]:
            taken = 0
            for item in stable_shuffle(by_level.get(level, []), f"tydi:{level}"):
                if taken >= PER_LEVEL:
                    break
                if not self.screen_arabic(item["passage"], item["id"], min_ratio=0.85):
                    continue
                record = self.accept({
                    **self.base_fields(), "id": f"reading:{item['id']}", "skill": "reading",
                    "task": "comprehension", "text_type": "passage", "level": level,
                    "level_basis": LevelBasis.estimated.value, "level_note": item["note"],
                    "content": item["passage"], "source_id": item["id"],
                    "questions": [{"question": item["question"], "answer": item["answer"]}]})
                if record is not None:
                    taken += 1
                    yield record
