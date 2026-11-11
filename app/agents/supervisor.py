"""Single central controller for routing, adaptation, review, and state updates."""

from app.agents.listening_agent import ListeningAgent
from app.agents.reading_agent import ReadingAgent
from app.agents.speaking_agent import SpeakingAgent
from app.agents.writing_agent import WritingAgent
from app.data.exercises import ACTIVITIES_BY_ID, ACTIVITY_CATALOG
from app.schemas.responses import Activity, ActivityType, ProficiencyLevel, Skill, SubmissionResponse
from app.services.critic import Critic
from app.services.learner_model import level_for_mastery, update_mastery
from app.services.policy_guard import fallback_feedback, may_present
from app.services.shared_memory import LearnerState, SharedMemory


class Supervisor:
    def __init__(self, memory: SharedMemory | None = None, critic: Critic | None = None) -> None:
        self.memory = memory or SharedMemory()
        self.critic = critic or Critic()
        self.agents = {
            Skill.reading: ReadingAgent(), Skill.listening: ListeningAgent(),
            Skill.speaking: SpeakingAgent(), Skill.writing: WritingAgent(),
        }

    def get_state(self, learner_id: str) -> LearnerState:
        state = self.memory.get(learner_id)
        state.level = level_for_mastery(state.mastery)
        return state

    def select_activity(self, learner_id: str, skill: Skill | None = None,
                        level: ProficiencyLevel | None = None,
                        activity_type: ActivityType | None = None) -> Activity:
        state = self.get_state(learner_id)
        selected_skill = skill or self._next_skill(state)
        selected_level = level or state.level
        agent = self.agents[selected_skill]
        candidates = [activity for activity in ACTIVITY_CATALOG
                      if activity.skill == selected_skill and activity.level == selected_level
                      and (activity_type is None or activity.activity_type == activity_type)]

        # Cross-skill recovery can prioritize an overdue vocabulary item in the requested skill.
        due = set(state.due_vocabulary())
        due_candidates = [activity for activity in candidates if due.intersection(activity.vocabulary)]
        if due_candidates:
            candidates = due_candidates

        # Rotate through unseen activities, then repeat the least recently attempted one.
        # Selection remains deterministic and centralized in the Supervisor.
        last_attempt: dict[str, int] = {}
        for index, attempt in enumerate(state.history):
            last_attempt[attempt["activity_id"]] = index
        candidates.sort(key=lambda activity: last_attempt.get(activity.activity_id, -1))
        return agent.generate_for_learner(selected_level, activity_type, candidates, state)

    def _next_skill(self, state: LearnerState) -> Skill:
        # Recover recurring cross-skill weaknesses first, otherwise practice the least-mastered skill.
        weak = state.recurring_weaknesses()
        if weak:
            weak_skills = {item.split(":", 1)[0] for item in weak}
            return next(skill for skill in Skill if skill.value in weak_skills)
        return min(Skill, key=lambda skill: state.mastery[skill])

    def _find_agent_activity(self, activity_id: str) -> Activity | None:
        for agent in self.agents.values():
            activity = agent.find_activity(activity_id)
            if activity is not None:
                return activity
        return None

    def submit(self, learner_id: str, activity_id: str, answer: str | None,
               audio_reference: str | None = None, transcript: str | None = None) -> SubmissionResponse:
        activity = ACTIVITIES_BY_ID.get(activity_id) or self._find_agent_activity(activity_id)
        if activity is None:
            raise KeyError(activity_id)
        state = self.get_state(learner_id)
        agent = self.agents[activity.skill]
        # Specialist receives the same centralized learner state used by every other agent.
        result = agent.assess(activity, answer, audio_reference, transcript, state)
        report = self.critic.review(result, activity)
        approved = may_present(report)
        state.record_attempt({"activity_id": activity_id, "skill": activity.skill.value,
                              "answer": answer or transcript, "approved": approved,
                              "correct": result.correct if approved else None})
        if approved:
            state.mastery[activity.skill] = update_mastery(state.mastery[activity.skill], bool(result.correct))
            state.level = level_for_mastery(state.mastery)
            if not result.correct:
                for tag in result.error_tags:
                    state.record_mistake(activity.skill, tag, activity_id)
            for word in activity.vocabulary:
                state.record_vocabulary(word, bool(result.correct))
            presented = result.feedback
            message = "Approved feedback returned; shared learner state updated."
        else:
            presented = fallback_feedback(report)
            message = "Attempt saved; mastery was not updated because feedback needs review."
        return {"learner_id": learner_id, "result": result, "critic": report,
                "presented_feedback": presented, "mastery": state.mastery,
                "state_updated": approved, "fallback": not approved, "message": message}
