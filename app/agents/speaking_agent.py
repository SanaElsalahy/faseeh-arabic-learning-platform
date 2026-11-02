from app.agents.base import SkillAgent
from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel, Skill
from app.services.shared_memory import LearnerState


class SpeakingAgent(SkillAgent):
    skill = Skill.speaking

    def generate_activity(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                          catalog: list[Activity]) -> Activity:
        return self._generate(level, activity_type, catalog)

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState) -> AgentResult:
        if audio_reference and not transcript:
            return self._result(activity, None, answer, "Speech recognition and pronunciation assessment are not installed.", 0.0, needs_review=True)
        spoken_text = transcript
        if not spoken_text:
            return self._result(activity, None, answer, "No speech transcript or text was supplied.", 0.0, needs_review=True)
        correct = spoken_text.strip().casefold() == activity.expected_answer.casefold()
        return self._result(activity, correct, spoken_text,
                            "Transcript text compared with the target; pronunciation was not assessed.",
                            0.75, needs_review=bool(audio_reference))
