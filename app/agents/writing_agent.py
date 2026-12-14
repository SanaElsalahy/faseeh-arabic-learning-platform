"""Writing agent: translation into Arabic, dictation, and guided free writing.

* ``translate_to_arabic`` - compared with the reference translation; a different wording is
  scored with the rubric (meaning, grammar, vocabulary, spelling) when an LLM is available.
* ``dictation`` - exact by nature: the response is compared word by word with the recording's
  text and the differing words are reported.
* ``free_writing`` - rubric assessment with corrections and constructive feedback.
* ``write_word`` (A1-A2) - write one Arabic word for an English meaning, built from the approved
  vocabulary entries; checked against the word, then by the AI meaning check (a synonym or a small
  spelling slip still counts). It is the first step of writing, before sentences and paragraphs.
"""

from __future__ import annotations

import re
from typing import Any, Optional

from app.agents.content_agent import (CRITERION_KEYED, CRITERION_RUBRIC, ContentSkillAgent)
from app.content.models import ContentRecord, VocabularyRecord, WritingRecord
from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel, Skill
from app.services.arabic_text import matches_any, tokenize
from app.services.shared_memory import LearnerState
from app.speech.metrics import edit_operations

INSTRUCTIONS = {
    "translate_to_arabic": "Write the Arabic translation of the English sentence.",
    "dictation": "Play the recording and type exactly what you hear in Arabic.",
    "free_writing": "Write your answer in Arabic. It is assessed with the rubric shown below.",
    "free_writing_feedback": "Write your feedback in Arabic. It is assessed with the rubric shown below.",
    "sentence_construction": "Build a correct Arabic sentence.",
    "write_word": "Type the word in Arabic. Diacritics are optional.",
}
WORD_LEVELS = ("A1", "A2")
WORD_SUFFIX = "#write_word"
WORD_POS = {"noun", "adj", "adjective", "verb", "adv", "adverb"}


def scoring_minimum(min_words: Optional[int]) -> int:
    """Shortest free-writing answer that is scored: half the target length, at least 3 words."""
    return max(3, int((min_words or 6) * 0.5))


class WritingAgent(ContentSkillAgent):
    skill = Skill.writing
    content_skill = "writing"
    TYPE_TASKS = {ActivityType.word: ("write_word",),
                  ActivityType.sentence: ("translate_to_arabic", "dictation", "sentence_construction"),
                  ActivityType.passage: ("free_writing",)}

    # ------------------------------------------------------------------ word writing (A1-A2)

    @staticmethod
    def _gloss(record: VocabularyRecord) -> str:
        """The first, plainest meaning ("numeral, number, figure / rate" -> "numeral")."""
        first = (record.glosses or [record.english_translation])[0]
        return re.split(r"[,;/]", first)[0].strip() or record.english_translation

    def _word_activity(self, record: VocabularyRecord) -> Activity:
        gloss = self._gloss(record)
        return Activity(
            **{**self.common_fields(record), "task": "write_word"}, activity_id=record.id + WORD_SUFFIX,
            activity_type=ActivityType.word, prompt=f"Write the Arabic word for: {gloss}",
            instructions=INSTRUCTIONS["write_word"], content=gloss,
            expected_answer=record.content, accepted_answers=[record.lemma],
            assessment_criteria=[CRITERION_KEYED], vocabulary=[record.content],
            details={"objective": "Spell a common word correctly in Arabic script.",
                     "part_of_speech": record.part_of_speech})

    def word_activities(self, level: str) -> list[Activity]:
        if level not in WORD_LEVELS:
            return []
        cached = self._activity_cache.get(f"words:{level}")
        if cached is None:
            cached = [self._word_activity(r) for r in self.store.query("vocabulary", level)
                      if isinstance(r, VocabularyRecord) and " " not in r.content.strip()
                      and r.part_of_speech.lower() in WORD_POS and len(self._gloss(r)) <= 30
                      and "(" not in self._gloss(r)]
            self._activity_cache[f"words:{level}"] = cached
        return cached

    def pool(self, level: str, activity_type: ActivityType | None = None,
             task: Optional[str] = None) -> list[Activity]:
        activities = super().pool(level, activity_type, task)
        if task in (None, "write_word") and activity_type in (None, ActivityType.word):
            activities = [*activities, *self.word_activities(level)]
        return activities

    def priority(self, learner_state: LearnerState) -> Optional[set[str]]:
        """Words due for vocabulary review come first as word-writing items."""
        due = set(learner_state.due_vocabulary())
        if not due:
            return None
        ids = {a.activity_id for level in WORD_LEVELS for a in self.word_activities(level)
               if set(a.vocabulary) & due}
        return ids or None

    def find_activity(self, activity_id: str) -> Activity | None:
        if activity_id.endswith(WORD_SUFFIX):
            record = self.content_record_for(activity_id)
            if isinstance(record, VocabularyRecord) and record.level in WORD_LEVELS:
                return self._word_activity(record)
            return None
        return super().find_activity(activity_id)

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        assert isinstance(record, WritingRecord)
        keyed = record.task != "free_writing"
        details: dict[str, Any] = {"objective": record.objective}
        if record.task == "free_writing":
            # response_kind / ideas are learner-interface hints; scoring is the same rubric.
            details.update({"grammar_targets": record.grammar_targets,
                            "vocabulary_targets": record.vocabulary_targets,
                            "min_words": record.min_words, "topic": record.title,
                            "response_kind": record.response_kind, "ideas": record.ideas})
        instructions = INSTRUCTIONS[record.task]
        if record.task == "free_writing" and record.response_kind == "feedback":
            instructions = INSTRUCTIONS["free_writing_feedback"]
        return [Activity(
            **self.common_fields(record), activity_id=record.id,
            activity_type=ActivityType.passage if record.task == "free_writing" else ActivityType.sentence,
            prompt=record.prompt, instructions=instructions,
            content=(record.english_translation or "") if record.task == "translate_to_arabic" else "",
            expected_answer=record.reference_answers[0] if keyed else "",
            accepted_answers=record.reference_answers[1:] if keyed else [],
            audio_reference=f"/audio/{record.audio}" if record.audio else None,
            audio_kind="human_recording" if record.audio else None,
            assessment_criteria=[CRITERION_KEYED if keyed else CRITERION_RUBRIC],
            rubric=record.rubric, details=details)]

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        if activity.task == "write_word" and activity.activity_id.endswith(WORD_SUFFIX):
            record = self.content_record_for(activity.activity_id)
            return self.keyed_result(activity, answer,
                                     source_note=f"Vocabulary entry {record.id if record else '?'} ({activity.source}).",
                                     tags_when_wrong=["spelling_or_word_choice"])
        record = self.record_for_activity(activity.activity_id)
        if not isinstance(record, WritingRecord):  # synthetic catalog item: original exact check
            correct = bool(answer and answer.strip() == activity.expected_answer)
            return self._result(activity, correct, answer,
                                "Exact match against the synthetic writing answer key.")
        note = f"Record {record.id} ({record.source})."
        if record.task == "dictation":
            return self._dictation(activity, record, answer, note)
        if record.task in ("translate_to_arabic", "sentence_construction"):
            return self._translation(activity, record, answer, note, context)
        return self._free_writing(activity, record, answer, note, context)

    # ------------------------------------------------------------------ tasks

    def _dictation(self, activity: Activity, record: WritingRecord, answer: str | None,
                   note: str) -> AgentResult:
        result = self.keyed_result(activity, answer, source_note=note,
                                   tags_when_wrong=["spelling_or_missing_words"])
        target, given = tokenize(activity.expected_answer), tokenize(answer)
        subs, dels, inss = edit_operations(target, given)
        errors = subs + dels + inss
        missing = [w for w in target if w not in given]
        extra = [w for w in given if w not in target]
        result.metrics = {"target_words": len(target), "written_words": len(given),
                          "word_errors": errors, "missing_or_misspelled": missing[:10],
                          "unexpected_words": extra[:10],
                          "word_accuracy": round(max(0.0, 1 - errors / len(target)), 3) if target else 0.0}
        result.score = result.metrics["word_accuracy"] if not result.correct else 1.0
        result.measured = ["spelling of every dictated word (answer-key match)"]
        if not result.correct and answer and answer.strip():
            parts = []
            if missing:
                parts.append("Missing or misspelled: " + "، ".join(missing[:6]) + ".")
            if extra:
                parts.append("Not in the recording: " + "، ".join(extra[:6]) + ".")
            result.tutor_feedback = " ".join(parts) or "The word order differs from the recording."
        return result

    def _translation(self, activity: Activity, record: WritingRecord, answer: str | None,
                     note: str, context: Optional[dict[str, Any]]) -> AgentResult:
        keys = [activity.expected_answer, *activity.accepted_answers]
        if matches_any(answer, keys):
            return self.keyed_result(activity, answer, source_note=note)
        precheck = self.production_precheck(activity, answer, min_words=1, source_note=note)
        if precheck is not None:
            precheck.reveal = {"reference_answer": activity.expected_answer}
            return precheck
        # A different wording may still be a correct translation: score it with the rubric.
        result = self.rubric_result(
            activity, answer or "", task_prompt=record.prompt, rubric=record.rubric,
            reference=activity.expected_answer, source_note=note, context=context)
        result.reveal = {**result.reveal, "reference_answer": activity.expected_answer}
        return result

    def _free_writing(self, activity: Activity, record: WritingRecord, answer: str | None,
                      note: str, context: Optional[dict[str, Any]]) -> AgentResult:
        minimum = scoring_minimum(record.min_words)
        precheck = self.production_precheck(activity, answer, min_words=minimum, source_note=note,
                                            asked_words=record.min_words)
        if precheck is not None:
            return precheck
        return self.rubric_result(
            activity, answer or "", task_prompt=record.prompt, rubric=record.rubric,
            reference=record.reference_answers[0] if record.reference_answers else None,
            targets=[*record.grammar_targets, *record.vocabulary_targets], source_note=note,
            context=context, extra_metrics={"min_words": record.min_words})
