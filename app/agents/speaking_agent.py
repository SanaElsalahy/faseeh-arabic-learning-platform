"""Speaking agent: read-aloud, repeat-after-audio and open scenarios.

What is measured and what is not is stated on every result:

* ``read_aloud`` / ``repeat_after_audio`` - the transcript of the learner's recording is compared
  with the target text (word error rate, missing and extra words). This measures whether the
  words were recognised, which is evidence of intelligibility, not a phonetic pronunciation score.
* ``scenario`` - the transcript is assessed with the rubric for task completion, grammar and
  vocabulary; fluency is approximated from length and speaking rate when audio metadata exists.
* Pronunciation (segmental and prosodic accuracy) is NOT assessed. That needs phonetic analysis
  that this system does not have, and the results say so.
"""

from __future__ import annotations

from typing import Any, Optional

from app.agents.content_agent import (CRITERION_KEYED, CRITERION_RUBRIC, ContentSkillAgent)
from app.content.models import ContentRecord, SpeakingRecord
from app.schemas.responses import Activity, ActivityType, AgentResult, Skill
from app.services.arabic_text import tokenize
from app.services.shared_memory import LearnerState
from app.speech import pronunciation
from app.speech.metrics import compare_transcripts

PRONUNCIATION_NOTE = ("pronunciation of individual sounds - checked only for read-aloud items when the "
                      "phoneme model is available; scenarios are judged on the words recognised")
PROSODY_NOTE = "stress, rhythm and intonation (prosody) - not assessed"
PRONUNCIATION_MEASURED = ("pronunciation: every sound compared with the vowelled target text by an automatic "
                          "phoneme model (no language model); consonant confusions such as ح/ه or ق/ك are named")
READ_ALOUD_PASS_WER = 0.25
INSTRUCTIONS = {
    "read_aloud": "Record yourself reading the Arabic sentence aloud.",
    "repeat_after_audio": "Play the recording, then record yourself repeating it.",
    "scenario": "Look at the example, then record your own answer to the situation.",
}


class SpeakingAgent(ContentSkillAgent):
    skill = Skill.speaking
    content_skill = "speaking"
    TYPE_TASKS = {ActivityType.sentence: ("read_aloud", "repeat_after_audio"),
                  ActivityType.passage: ("scenario",)}

    def build_activities(self, record: ContentRecord) -> list[Activity]:
        assert isinstance(record, SpeakingRecord)
        scenario = record.task == "scenario"
        return [Activity(
            **self.common_fields(record), activity_id=record.id,
            activity_type=ActivityType.passage if scenario else ActivityType.sentence,
            prompt=record.prompt, instructions=INSTRUCTIONS[record.task],
            content=record.content if not scenario else "",
            expected_answer="" if scenario else record.content,
            audio_reference=f"/audio/{record.reference_audio}" if record.reference_audio else None,
            audio_kind="human_recording" if record.reference_audio else None,
            assessment_criteria=[CRITERION_RUBRIC if scenario else CRITERION_KEYED],
            rubric=record.rubric,
            details={"scenario": record.scenario, "expected_elements": record.expected_elements,
                     "language_objectives": record.language_objectives,
                     "ideas": record.ideas, "example": record.example, "pronunciation_scored": False})]

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState,
               context: Optional[dict[str, Any]] = None) -> AgentResult:
        record = self.record_for_activity(activity.activity_id)
        spoken = (transcript or "").strip() or (answer or "").strip()
        if not isinstance(record, SpeakingRecord):  # synthetic catalog item
            if audio_reference and not transcript:
                return self._result(activity, None, answer,
                                    "Speech recognition and pronunciation assessment are not installed.",
                                    0.0, needs_review=True)
            if not spoken:
                return self._result(activity, None, answer, "No speech transcript or text was supplied.",
                                    0.0, needs_review=True)
            correct = spoken.casefold() == activity.expected_answer.casefold()
            return self._result(activity, correct, spoken,
                                "Transcript text compared with the target; pronunciation was not assessed.",
                                0.75, needs_review=bool(audio_reference))
        asr = (context or {}).get("asr") or {}
        note = f"Record {record.id} ({record.source})."
        if not spoken:
            result = self._result(activity, False, None, f"No speech was recognised and no transcript "
                                  f"was supplied. {note}", 0.9)
            result.error_tags = ["no_speech"]
            result.score = 0.0
            result.not_measured = [PRONUNCIATION_NOTE]
            return result
        if record.task == "scenario":
            return self._scenario(activity, record, spoken, asr, note, context)
        return self._read_aloud(activity, record, spoken, asr, note)

    def _read_aloud(self, activity: Activity, record: SpeakingRecord, spoken: str,
                    asr: dict[str, Any], note: str) -> AgentResult:
        comparison = compare_transcripts(record.content, spoken, lenient=True)
        heard = asr.get("phonemes")
        pron = pronunciation.assess(record.content, heard) if heard else None
        correct = comparison.wer <= READ_ALOUD_PASS_WER and (pron is None or pron.score >= pronunciation.PASS_SCORE)
        source = ("Whisper transcript" if asr.get("provider") else "typed transcript")
        result = self._result(activity, correct, spoken,
                              f"{source} compared with the target text: WER {comparison.wer:.2f} "
                              f"(pass <= {READ_ALOUD_PASS_WER}). {note}",
                              0.85 if asr.get("provider") else 0.75)
        result.correction = None if correct else record.content
        result.score = round(comparison.word_accuracy, 3) if pron is None else \
            round((comparison.word_accuracy + pron.score) / 2, 3)
        clarity = word_clarity(asr)
        result.metrics = {**comparison.as_metrics(), "transcript_source": source, **_asr_metrics(asr),
                          **clarity}
        result.error_tags = [] if correct else (
            ["words_not_recognised"] if comparison.wer > READ_ALOUD_PASS_WER else ["pronunciation"])
        result.vocabulary_difficulties = comparison.missing_words[:5]
        result.measured = ["word accuracy of the recognised speech against the target (WER)"]
        if clarity:
            result.measured.append(CLARITY_NOTE)
        result.not_measured = [PROSODY_NOTE] if pron else [PRONUNCIATION_NOTE, PROSODY_NOTE]
        result.reveal = {"target_text": record.content, "recognised_text": spoken}
        if pron is not None:
            result.metrics.update(pron.as_metrics())
            result.measured.append(PRONUNCIATION_MEASURED)
            result.evidence += (f" Pronunciation {pron.score:.2f} (pass >= {pronunciation.PASS_SCORE}; "
                                f"{pron.mode.replace('_', ' ')}).")
            result.reveal["pronunciation"] = {"score": pron.score, "consonant_accuracy": pron.consonant_accuracy,
                                              "vowel_accuracy": pron.vowel_accuracy,
                                              "findings": [f["message"] for f in pron.findings[:4]]}
        if clarity.get("unclear_words"):
            result.reveal["unclear_words"] = clarity["unclear_words"]
        tips = []
        if pron is not None and pron.findings:
            tips.append("Pronunciation: " + " ".join(f["message"] for f in pron.findings[:3]))
        if comparison.missing_words and not correct:
            tips.append("These target words were not recognised in your recording: "
                        + "، ".join(comparison.missing_words[:6])
                        + ". Say them slowly and clearly, then record again.")
        if clarity.get("unclear_words"):
            tips.append("The recogniser was unsure about: " + "، ".join(clarity["unclear_words"][:6])
                        + ". Try these words again more slowly (a clarity hint, not a pronunciation grade).")
        if tips:
            result.tutor_feedback = " ".join(tips)
        return result

    def _scenario(self, activity: Activity, record: SpeakingRecord, spoken: str,
                  asr: dict[str, Any], note: str, context: Optional[dict[str, Any]]) -> AgentResult:
        precheck = self.production_precheck(activity, spoken, min_words=5, source_note=note)
        if precheck is not None:
            precheck.not_measured = [PRONUNCIATION_NOTE]
            return precheck
        fluency = _fluency(spoken, asr)
        result = self.rubric_result(
            activity, spoken, task_prompt=f"{record.scenario} {record.prompt}", rubric=record.rubric,
            expected_elements=record.expected_elements, targets=record.language_objectives,
            source_note=note, context=context,
            extra_metrics={**fluency, **_asr_metrics(asr), **word_clarity(asr)})
        result.not_measured = [PRONUNCIATION_NOTE]
        if "words_per_minute" not in fluency:
            result.not_measured.append("fluency timing (no audio duration available)")
        return result


CLARITY_NOTE = ("word clarity hint: how confident the speech recogniser was about each word "
                "(not a pronunciation score)")
UNCLEAR_PROBABILITY = 0.5


def word_clarity(asr: dict[str, Any]) -> dict[str, Any]:
    """Summarise Whisper's per-word probabilities. Empty when no word timings are available."""
    words = [w for w in asr.get("words") or [] if isinstance(w, dict) and w.get("word")]
    if not words:
        return {}
    probabilities = [float(w.get("probability", 0.0)) for w in words]
    unclear = [w["word"] for w in words if float(w.get("probability", 0.0)) < UNCLEAR_PROBABILITY]
    return {"word_clarity": round(sum(probabilities) / len(probabilities), 3),
            "unclear_words": unclear[:10],
            "word_confidences": [{"word": w["word"], "probability": w.get("probability")} for w in words][:40]}


def _asr_metrics(asr: dict[str, Any]) -> dict[str, Any]:
    return {k: asr[k] for k in ("provider", "model", "language", "language_probability",
                                "duration_seconds", "avg_logprob") if k in asr}


def _fluency(spoken: str, asr: dict[str, Any]) -> dict[str, Any]:
    words = len(tokenize(spoken))
    duration = asr.get("duration_seconds")
    metrics: dict[str, Any] = {"spoken_words": words}
    if duration:
        metrics["words_per_minute"] = round(words / duration * 60, 1)
    return metrics
