from app.agents.base import SkillAgent
from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel, Skill
from app.services.shared_memory import LearnerState


class ListeningAgent(SkillAgent):
    skill = Skill.listening

    def generate_activity(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                          catalog: list[Activity]) -> Activity:
        return self._generate(level, activity_type, catalog)

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState) -> AgentResult:
        if not audio_reference:
            return self._result(activity, None, answer, "No playable audio provider or audio reference is configured.", 0.0, needs_review=True)
        correct = bool(answer and answer.strip().casefold() == activity.expected_answer.casefold())
        return self._result(activity, correct, answer, "Answer matched to the synthetic listening answer key; audio playback is external.")
