"""Listening agent: approved audio. The curriculum uses human recordings only (Nahw.ai, FLEURS);
browser TTS of approved text is still supported for records that ask for it.

The transcript is hidden until the learner has answered; Whisper is not involved in listening
(audio is played, not recognised). Answers are compared with the answer key deterministically.
"""

from __future__ import annotations

from typing import Any, Optional

from app.agents.content_agent import CRITERION_KEYED, ContentSkillAgent
from app.content.models import ContentRecord, ListeningRecord
from app.schemas.responses import Activity, ActivityType, AgentResult, Skill
from app.services.shared_memory import LearnerState

INSTRUCTIONS = {
    "listen_and_choose": "Play the audio (you may replay it), then choose the sentence you heard.",
    "listen_and_answer": "Play the audio, then answer the question about what you heard.",
}


class ListeningAgent(ContentSkillAgent):
    skill = Skill.listening
    content_skill = "listening"
    TYPE_TASKS = {ActivityType.sentence: ("listen_and_choose",),
                  ActivityType.passage: ("listen_and_answer",)}

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        assert isinstance(record, ListeningRecord)
        activities = []
        tts = record.audio.startswith("tts:")
        for number, question in enumerate(record.questions, start=1):
            suffix = f"#q{number}" if len(record.questions) > 1 else ""
            activities.append(Activity(
                **self.common_fields(record), activity_id=f"{record.id}{suffix}",
                activity_type=ActivityType.sentence if record.task == "listen_and_choose"
                else ActivityType.passage,
                prompt=question.question, instructions=INSTRUCTIONS[record.task],
                content="",  # the transcript is never shown before answering
                choices=list(question.choices), expected_answer=question.answer,
                accepted_answers=question.accepted_answers,
                audio_reference=None if tts else f"/audio/{record.audio}",
                audio_kind=record.audio_kind, tts_text=record.content if tts else None,
                transcript=record.content, english=record.english_translation,
                assessment_criteria=[CRITERION_KEYED],
                details={"duration_seconds": record.duration_seconds, "speaker": record.speaker,
                         "speaker_note": record.speaker_note, "audio_kind": record.audio_kind,
                         "replayable": True}))
        return activities

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        record = self.record_for_activity(activity.activity_id)
        if not isinstance(record, ListeningRecord):  # synthetic catalog item
            if not audio_reference:
                return self._result(activity, None, answer,
                                    "No playable audio provider or audio reference is configured.",
                                    0.0, needs_review=True)
            return self.legacy_exact(activity, answer,
                                     "Answer matched to the synthetic listening answer key; audio playback is external.")
        result = self.keyed_result(
            activity, answer, source_note=f"Record {record.id} ({record.source}, {record.audio_kind}).",
            reveal={"transcript": record.content,
                    **({"english_translation": record.english_translation}
                       if record.english_translation else {})},
            tags_when_wrong=["listening_comprehension"])
        result.measured = ["comprehension of the recording (answer-key match)"]
        result.not_measured = ["the learner's own pronunciation (not a speaking task)"]
        return result
