"""One centralized in-memory learner state shared by the Supervisor and all agents."""

from dataclasses import dataclass, field
from datetime import datetime, timezone

from app.schemas.responses import ProficiencyLevel, Skill


@dataclass
class LearnerState:
    learner_id: str
    level: ProficiencyLevel = ProficiencyLevel.a1
    mastery: dict[Skill, float] = field(default_factory=lambda: {skill: 0.2 for skill in Skill})
    history: list[dict] = field(default_factory=list)
    mistakes: list[dict] = field(default_factory=list)
    vocabulary: dict[str, dict] = field(default_factory=dict)

    def record_attempt(self, entry: dict) -> None:
        self.history.append({**entry, "timestamp": datetime.now(timezone.utc).isoformat()})

    def record_mistake(self, skill: Skill, tag: str, activity_id: str) -> None:
        self.mistakes.append({"skill": skill.value, "tag": tag, "activity_id": activity_id})

    def record_vocabulary(self, word: str, known: bool) -> None:
        item = self.vocabulary.setdefault(word, {"correct_streak": 0, "review_interval_days": 1})
        now = datetime.now(timezone.utc)
        if known:
            item["correct_streak"] += 1
            item["review_interval_days"] = min(30, max(1, item["review_interval_days"] * 2))
        else:
            item["correct_streak"] = 0
            item["review_interval_days"] = 1
        from datetime import timedelta

        item["last_seen"] = now.isoformat()
        item["next_review"] = (now + timedelta(days=item["review_interval_days"])).isoformat()

    def due_vocabulary(self) -> list[str]:
        now = datetime.now(timezone.utc)
        due = []
        for word, item in self.vocabulary.items():
            next_review = item.get("next_review")
            if not next_review or datetime.fromisoformat(next_review) <= now:
                due.append(word)
        return due

    def recurring_weaknesses(self) -> list[str]:
        counts: dict[str, int] = {}
        for mistake in self.mistakes:
            label = f"{mistake['skill']}:{mistake['tag']}"
            counts[label] = counts.get(label, 0) + 1
        return sorted(label for label, count in counts.items() if count >= 2)


class SharedMemory:
    """Central learner store. Skill agents receive the same LearnerState instance."""

    def __init__(self) -> None:
        self._learners: dict[str, LearnerState] = {}

    def get(self, learner_id: str) -> LearnerState:
        return self._learners.setdefault(learner_id, LearnerState(learner_id=learner_id))
