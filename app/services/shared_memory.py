"""One centralized learner state shared by the Supervisor and all agents.

The working copy lives in memory (:class:`LearnerState`). When a
:class:`~app.database.repository.LearnerRepository` is attached, the state is loaded from it on
first access and every change is written through, so progress survives a restart.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any, Optional

from app.schemas.responses import ProficiencyLevel, Skill

PRIOR_MASTERY = 0.2
MAX_REVIEW_INTERVAL_DAYS = 30
KNOWN_STREAK = 3


def _now() -> datetime:
    return datetime.now(timezone.utc)


@dataclass
class LearnerState:
    learner_id: str
    level: ProficiencyLevel = ProficiencyLevel.a1
    mastery: dict[Skill, float] = field(default_factory=lambda: {skill: PRIOR_MASTERY for skill in Skill})
    history: list[dict] = field(default_factory=list)
    mistakes: list[dict] = field(default_factory=list)
    vocabulary: dict[str, dict] = field(default_factory=dict)
    grammar: dict[str, dict] = field(default_factory=dict)      # topic -> attempts/correct/mastery
    reviews: dict[str, dict] = field(default_factory=dict)      # "<type>:<id>" -> schedule entry
    level_source: str = "estimated"                             # estimated | self_selected | placement
    placement: Optional[dict] = None                            # latest placement report (snapshot)
    attempt_keys: dict[str, Any] = field(default_factory=dict)  # idempotency: key -> response
    repository: Any = field(default=None, repr=False, compare=False)

    # ------------------------------------------------------------------ attempts

    def record_attempt(self, entry: dict) -> None:
        self.history.append({**entry, "timestamp": _now().isoformat()})

    def record_mistake(self, skill: Skill, tag: str, activity_id: str) -> None:
        self.mistakes.append({"skill": skill.value, "tag": tag, "activity_id": activity_id})
        if self.repository is not None:
            self.repository.add_mistake(self.learner_id, skill.value, tag, activity_id)

    # ------------------------------------------------------------------ vocabulary (spaced review)

    def record_vocabulary(self, word: str, known: bool) -> None:
        item = self.vocabulary.setdefault(word, {"correct_streak": 0, "review_interval_days": 1,
                                                 "exposures": 0})
        now = _now()
        item["exposures"] = int(item.get("exposures", 0)) + 1
        if known:
            item["correct_streak"] += 1
            item["review_interval_days"] = min(MAX_REVIEW_INTERVAL_DAYS,
                                               max(1, item["review_interval_days"] * 2))
        else:
            item["correct_streak"] = 0
            item["review_interval_days"] = 1
        item["status"] = "known" if item["correct_streak"] >= KNOWN_STREAK else "learning"
        item["last_seen"] = now.isoformat()
        item["next_review"] = (now + timedelta(days=item["review_interval_days"])).isoformat()
        if self.repository is not None:
            self.repository.save_vocabulary(self.learner_id, word, item)
        self.schedule_review("vocabulary", word, known, interval_days=item["review_interval_days"])

    def due_vocabulary(self) -> list[str]:
        now = _now()
        due = []
        for word, item in self.vocabulary.items():
            next_review = item.get("next_review")
            if not next_review or datetime.fromisoformat(next_review) <= now:
                due.append(word)
        return due

    def known_vocabulary(self) -> list[str]:
        return [w for w, item in self.vocabulary.items() if item.get("correct_streak", 0) >= KNOWN_STREAK]

    # ------------------------------------------------------------------ grammar

    def record_grammar(self, topic: str, correct: bool) -> None:
        from app.services.learner_model import update_mastery
        item = self.grammar.setdefault(topic, {"attempts": 0, "correct": 0, "mastery": PRIOR_MASTERY})
        item["attempts"] += 1
        item["correct"] += int(correct)
        item["mastery"] = update_mastery(item["mastery"], correct)
        item["last_seen"] = _now().isoformat()
        if self.repository is not None:
            self.repository.save_grammar(self.learner_id, topic, correct)
        previous = self.reviews.get(f"grammar:{topic}", {}).get("interval_days", 1)
        self.schedule_review("grammar", topic, correct,
                             interval_days=min(MAX_REVIEW_INTERVAL_DAYS, previous * 2) if correct else 1)

    def grammar_weaknesses(self) -> list[str]:
        """Topics attempted at least twice with under 60% correct, weakest first."""
        weak = [(item["correct"] / item["attempts"], topic) for topic, item in self.grammar.items()
                if item["attempts"] >= 2 and item["correct"] / item["attempts"] < 0.6]
        return [topic for _, topic in sorted(weak)]

    # ------------------------------------------------------------------ review schedule

    def schedule_review(self, item_type: str, item_id: str, success: bool, *, interval_days: int) -> None:
        due = (_now() + timedelta(days=interval_days)).isoformat()
        entry = self.reviews.setdefault(f"{item_type}:{item_id}", {"repetitions": 0})
        entry.update({"item_type": item_type, "item_id": item_id, "due_at": due,
                      "interval_days": interval_days,
                      "last_result": "correct" if success else "incorrect",
                      "repetitions": entry.get("repetitions", 0) + 1})
        if self.repository is not None:
            self.repository.schedule_review(self.learner_id, item_type, item_id, due, interval_days,
                                            entry["last_result"])

    def due_reviews(self) -> list[dict]:
        now = _now().isoformat()
        return sorted((e for e in self.reviews.values() if e["due_at"] <= now),
                      key=lambda e: e["due_at"])

    # ------------------------------------------------------------------ weaknesses

    def recurring_weaknesses(self) -> list[str]:
        counts: dict[str, int] = {}
        for mistake in self.mistakes:
            label = f"{mistake['skill']}:{mistake['tag']}"
            counts[label] = counts.get(label, 0) + 1
        return sorted(label for label, count in counts.items() if count >= 2)


class SharedMemory:
    """Central learner store. Skill agents receive the same LearnerState instance."""

    def __init__(self, repository: Any = None) -> None:
        self._learners: dict[str, LearnerState] = {}
        self.repository = repository

    def get(self, learner_id: str) -> LearnerState:
        state = self._learners.get(learner_id)
        if state is None:
            state = LearnerState(learner_id=learner_id, repository=self.repository)
            if self.repository is not None:
                self._hydrate(state)
            self._learners[learner_id] = state
        return state

    def _hydrate(self, state: LearnerState) -> None:
        repo = self.repository
        profile = repo.ensure_learner(state.learner_id)
        state.level_source = profile.get("level_source", "estimated")
        for skill_name, row in repo.skill_mastery(state.learner_id).items():
            try:
                state.mastery[Skill(skill_name)] = float(row["mastery"])
            except ValueError:
                continue
        state.vocabulary = repo.vocabulary(state.learner_id)
        state.grammar = repo.grammar(state.learner_id)
        state.mistakes = [{"skill": m["skill"], "tag": m["tag"], "activity_id": m["activity_id"]}
                          for m in repo.mistakes(state.learner_id)]
        state.reviews = {f"{r['item_type']}:{r['item_id']}": r for r in repo.reviews(state.learner_id)}
        placements = repo.placements(state.learner_id) if hasattr(repo, "placements") else []
        state.placement = placements[0]["report"] if placements else None
        for row in reversed(repo.attempts(state.learner_id, limit=200)):
            state.history.append({"activity_id": row["activity_id"], "skill": row["skill"],
                                  "answer": row["answer"], "approved": row["critic_approved"],
                                  "correct": row["correct"] if row["critic_approved"] else None,
                                  "timestamp": row["created_at"]})

    def forget(self, learner_id: str) -> None:
        """Drop the in-memory copy (the next ``get`` reloads from the repository)."""
        self._learners.pop(learner_id, None)

    def learner_ids(self) -> list[str]:
        return sorted(self._learners)
