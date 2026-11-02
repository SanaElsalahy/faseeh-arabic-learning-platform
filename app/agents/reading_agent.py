from app.agents.base import SkillAgent
from app.schemas.responses import Activity, ActivityType, AgentResult, ProficiencyLevel, Skill
from app.services.shared_memory import LearnerState


class ReadingAgent(SkillAgent):
    skill = Skill.reading

    def generate_activity(self, level: ProficiencyLevel, activity_type: ActivityType | None,
                          catalog: list[Activity]) -> Activity:
        return self._generate(level, activity_type, catalog)

    def assess(self, activity: Activity, answer: str | None, audio_reference: str | None,
               transcript: str | None, learner_state: LearnerState) -> AgentResult:
        correct = bool(answer and answer.strip().casefold() == activity.expected_answer.casefold())
        return self._result(activity, correct, answer, "Exact match against the synthetic activity answer key.")
