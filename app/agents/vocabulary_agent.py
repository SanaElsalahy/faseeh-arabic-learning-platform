"""Vocabulary agent: teaches words, generates practice, tracks known/unknown words.

Practice items are built deterministically from approved vocabulary entries:
``ar_to_en`` (give the English meaning), ``en_to_ar`` (write the Arabic word) and ``recognise``
(multiple choice). Due spaced-repetition words are served first.
"""

from __future__ import annotations

from typing import Any, Optional

from app.agents.content_agent import CRITERION_KEYED, ContentSkillAgent
from app.content.glosses import clearly_different, gloss_alternatives
from app.content.models import ContentRecord, VocabularyRecord
from app.data.importers.base import stable_shuffle
from app.schemas.responses import Activity, ActivityType, AgentResult, Skill
from app.services.arabic_text import search_text
from app.services.shared_memory import LearnerState

PRACTICE_TASKS = ("recognise", "ar_to_en", "en_to_ar")


class VocabularyAgent(ContentSkillAgent):
    skill = Skill.vocabulary
    content_skill = "vocabulary"
    TYPE_TASKS = {ActivityType.word: PRACTICE_TASKS}

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        assert isinstance(record, VocabularyRecord)
        base = self.common_fields(record)
        accepted = list(dict.fromkeys([*record.glosses, *gloss_alternatives(record.english_translation)]))
        # Practice items never carry the example sentence or the lemma in learner-visible fields:
        # both would reveal the answer. They are returned in ``reveal`` after answering.
        details = {"part_of_speech": record.part_of_speech, "has_example": record.example is not None}
        activities = [
            Activity(**{**base, "task": "recognise"}, activity_id=f"{record.id}#recognise",
                     activity_type=ActivityType.word,
                     prompt="Choose the English meaning.", instructions="Read the Arabic word and pick its meaning.",
                     content=record.lemma, choices=self._choices(record),
                     expected_answer=record.english_translation, accepted_answers=accepted,
                     assessment_criteria=[CRITERION_KEYED], vocabulary=[record.content],
                     details={**details, "lemma": record.lemma, "romanization": record.romanization}),
            Activity(**{**base, "task": "ar_to_en"}, activity_id=f"{record.id}#ar_to_en",
                     activity_type=ActivityType.word,
                     prompt="What does this word mean in English?", instructions="Type the English meaning.",
                     content=record.lemma, expected_answer=record.english_translation,
                     accepted_answers=accepted, assessment_criteria=[CRITERION_KEYED],
                     vocabulary=[record.content],
                     details={**details, "lemma": record.lemma, "romanization": record.romanization}),
            Activity(**{**base, "task": "en_to_ar"}, activity_id=f"{record.id}#en_to_ar",
                     activity_type=ActivityType.word,
                     prompt=f"Write the Arabic word for: {record.english_translation}",
                     instructions="Type the Arabic word (diacritics optional).",
                     content=record.english_translation, expected_answer=record.content,
                     accepted_answers=[record.lemma], assessment_criteria=[CRITERION_KEYED],
                     vocabulary=[record.content], details=details),
        ]
        return activities

    def _choices(self, record: VocabularyRecord) -> list[str]:
        others = [r.english_translation for r in self.store.query("vocabulary", record.level)
                  if r.id != record.id and r.english_translation != record.english_translation
                  and clearly_different(r.english_translation, [record.english_translation, *record.glosses])]
        distractors = stable_shuffle(others, record.id)[:3]
        return sorted([record.english_translation, *distractors])

    # ------------------------------------------------------------------ selection

    def priority(self, learner_state: LearnerState) -> Optional[set[str]]:
        due = set(learner_state.due_vocabulary())
        if not due:
            return None
        ids = set()
        for record in self.store.records.get("vocabulary", []):
            if record.content in due:
                ids.update(a.activity_id for a in self.activities_for(record))
        return ids or None

    # ------------------------------------------------------------------ teaching

    def lesson(self, activity: Activity, *, use_llm: bool = False) -> Optional[dict[str, Any]]:
        record = self.record_for_activity(activity.activity_id)
        if not isinstance(record, VocabularyRecord):
            return None
        return {"word": record.content, "lemma": record.lemma, "romanization": record.romanization,
                "part_of_speech": record.part_of_speech, "meaning": record.english_translation,
                "glosses": record.glosses,
                "example": record.example.model_dump() if record.example else None,
                "level": record.level, "level_note": record.level_note, "source": record.source,
                "reveals_answer": True,
                "notice": "Study card: shows the word, its meaning and an example (teaching mode)."}

    def search(self, query: str, limit: int = 20) -> list[dict[str, Any]]:
        key = search_text(query)
        if not key:
            return []
        hits = []
        for record in self.store.records.get("vocabulary", []):
            assert isinstance(record, VocabularyRecord)
            haystack = " ".join([search_text(record.content), search_text(record.lemma),
                                 " ".join(search_text(g) for g in record.glosses)])
            if key in haystack:
                hits.append({"id": record.id, "word": record.content, "lemma": record.lemma,
                             "english": record.english_translation, "glosses": record.glosses,
                             "part_of_speech": record.part_of_speech, "level": record.level,
                             "example": record.example.model_dump() if record.example else None})
            if len(hits) >= limit:
                break
        return hits

    def glossary(self, text: str, *, exclude: Optional[list[str]] = None, limit: int = 12) -> list[dict[str, Any]]:
        """Vocabulary assistance for a text: approved glosses for its words, matched by lemma.

        Uses the Arabic NLP service (CAMeL morphology when installed) to lemmatize, then looks
        each lemma up in the approved vocabulary store. Words listed in ``exclude`` (answer keys)
        are never glossed.
        """
        from app.services import arabic_nlp
        banned = {search_text(x) for x in (exclude or []) if x}
        by_key: dict[str, VocabularyRecord] = {}
        for record in self.store.records.get("vocabulary", []):
            assert isinstance(record, VocabularyRecord)
            by_key.setdefault(search_text(record.content), record)
            by_key.setdefault(search_text(record.lemma), record)
        out, seen = [], set()
        for analysis in arabic_nlp.analyze_text(text):
            for key in (search_text(analysis.lemma), search_text(analysis.token)):
                record = by_key.get(key)
                if record and record.id not in seen and search_text(record.content) not in banned \
                        and search_text(record.english_translation) not in banned:
                    seen.add(record.id)
                    out.append({"word": analysis.token, "lemma": record.lemma,
                                "english": record.english_translation, "part_of_speech": record.part_of_speech,
                                "analysis_source": analysis.source})
                    break
            if len(out) >= limit:
                break
        return out

    def mastery_report(self, learner_state: LearnerState) -> dict[str, Any]:
        items = learner_state.vocabulary
        known = [w for w, i in items.items() if i.get("correct_streak", 0) >= 3]
        learning = [w for w in items if w not in known]
        return {"known": sorted(known), "learning": sorted(learning),
                "due_for_review": learner_state.due_vocabulary(), "tracked": len(items)}

    # ------------------------------------------------------------------ assessment

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        record = self.record_for_activity(activity.activity_id)
        if not isinstance(record, VocabularyRecord):
            return self.legacy_exact(activity, answer, "Exact match against the synthetic answer key.")
        reveal = {"meaning": record.english_translation, "lemma": record.lemma,
                  "example": record.example.model_dump() if record.example else None}
        result = self.keyed_result(activity, answer,
                                   source_note=f"Entry {record.lemma} ({record.source}).",
                                   reveal=reveal, tags_when_wrong=["vocabulary"])
        result.vocabulary_difficulties = [] if result.correct else [record.content]
        return result
