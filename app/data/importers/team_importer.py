"""Faseeh team-authored content (``raw/team/*.json``): grammar, writing prompts, speaking
scenarios and beginner reading passages.

These records are original project work, not external data. They are imported with
``review_status = team_draft`` until an Arabic-as-a-foreign-language teacher signs them off.
"""

from __future__ import annotations

import json
from typing import Iterable, Optional

from app.content.models import ContentRecord, LevelBasis, ReviewStatus
from app.data.importers.base import BaseImporter, RawSourceUnavailable

DESIGN_NOTE = ("placed by the Faseeh team when designing the item (draft; not yet reviewed by a "
               "qualified teacher)")


class TeamImporter(BaseImporter):
    name = "team"
    source = "faseeh_team"

    def _load(self, filename: str):
        path = self.ctx.content_root / "raw" / "team" / filename
        if not path.is_file():
            raise RawSourceUnavailable(f"{path} not found")
        return json.loads(path.read_text(encoding="utf-8"))

    def _base(self, level: str) -> dict:
        return {**self.base_fields(review_status=ReviewStatus.team_draft), "level": level,
                "level_basis": LevelBasis.curriculum_design.value, "level_note": DESIGN_NOTE}

    def collect(self) -> Iterable[Optional[ContentRecord]]:
        self.report.raw_location = "app/data/learning_content/raw/team/"
        yield from self._grammar()
        yield from self._writing()
        yield from self._speaking()
        yield from self._reading()

    def _grammar(self) -> Iterable[Optional[ContentRecord]]:
        for topic in self._load("grammar_topics.json"):
            self.report.read += 1
            yield self.accept({
                **self._base(topic["level"]), "id": f"grammar:{topic['id']}", "skill": "grammar",
                "task": "grammar_topic", "topic": topic["topic"], "title": topic["title"],
                "content": topic["explanation_ar"], "explanation_en": topic["explanation_en"],
                "explanation_ar": topic["explanation_ar"], "rules": topic["rules"],
                "examples": topic["examples"], "exceptions": topic.get("exceptions", []),
                "exercises": topic["exercises"], "cefr_justification": topic["cefr_justification"],
                "summary": topic.get("summary"), "common_mistakes": topic.get("common_mistakes", []),
                "source_id": topic["id"]}, dedupe_key=topic["id"])

    def _writing(self) -> Iterable[Optional[ContentRecord]]:
        data = self._load("writing_prompts.json")
        for prompt in data["prompts"]:
            self.report.read += 1
            yield self.accept({
                **self._base(prompt["level"]), "id": f"writing:{prompt['id']}", "skill": "writing",
                "task": "free_writing", "title": prompt["topic"], "prompt": prompt["prompt"],
                "objective": prompt["objective"], "rubric": data["rubric"],
                "grammar_targets": prompt.get("grammar_targets", []),
                "vocabulary_targets": prompt.get("vocabulary_targets", []),
                "min_words": prompt.get("min_words"),
                "reference_answers": [prompt["example"]] if prompt.get("example") else [],
                "ideas": prompt.get("ideas", []),
                "response_kind": prompt.get("response_kind", "answer"),
                "source_id": prompt["id"]}, dedupe_key=prompt["id"])

    def _speaking(self) -> Iterable[Optional[ContentRecord]]:
        data = self._load("speaking_scenarios.json")
        for item in data["scenarios"]:
            self.report.read += 1
            yield self.accept({
                **self._base(item["level"]), "id": f"speaking:{item['id']}", "skill": "speaking",
                "task": "scenario", "scenario": item["scenario"], "prompt": item["prompt"],
                "expected_elements": item["expected_elements"], "rubric": data["rubric"],
                "language_objectives": item.get("language_objectives", []),
                "ideas": item.get("ideas", []), "example": item.get("example"),
                "source_id": item["id"]}, dedupe_key=item["id"])

    def _reading(self) -> Iterable[Optional[ContentRecord]]:
        for passage in self._load("reading_passages.json"):
            for number, question in enumerate(passage["questions"], start=1):
                self.report.read += 1
                yield self.accept({
                    **self._base(passage["level"]), "id": f"reading:{passage['id']}_q{number}",
                    "skill": "reading", "task": "comprehension", "text_type": "passage",
                    "title": passage["title"], "topic": passage.get("topic"),
                    "content": passage["arabic"], "english_translation": passage["english"],
                    "questions": [question], "source_id": passage["id"]},
                    dedupe_key=f"{passage['id']}_q{number}")
