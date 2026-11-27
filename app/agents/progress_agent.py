"""Progress / learner-intelligence agent.

Owns every change to the learner model: mastery (BKT per skill), vocabulary and grammar
tracking, spaced-repetition scheduling, weakness detection and activity recommendations. It is
the only component that updates mastery, and it does so only for Critic-approved results.
"""

from __future__ import annotations

from typing import Any, Optional

from app.content.store import ContentStore, get_content_store
from app.schemas.responses import Activity, AgentResult, ProficiencyLevel, Skill
from app.services.learner_model import (level_for_mastery, level_for_value, mastery_for_level,
                                        update_mastery)
from app.services.shared_memory import LearnerState

SKILL_ORDER = [Skill.vocabulary, Skill.reading, Skill.grammar, Skill.listening, Skill.writing,
               Skill.speaking]


NO_RESPONSE_TAGS = {"no_answer", "no_speech"}


class ProgressAgent:
    def __init__(self, store: Optional[ContentStore] = None) -> None:
        self._store = store

    @property
    def store(self) -> ContentStore:
        return self._store or get_content_store()

    # ------------------------------------------------------------------ level

    def refresh_level(self, state: LearnerState) -> ProficiencyLevel:
        if state.level_source not in ("self_selected", "placement") or state.history:
            state.level = level_for_mastery(state.mastery)
        return state.level

    def set_level(self, state: LearnerState, level: ProficiencyLevel) -> None:
        """Onboarding: the learner picks a level; mastery priors start at that band."""
        state.level = ProficiencyLevel(level)
        state.level_source = "self_selected"
        for skill in Skill:
            state.mastery[skill] = mastery_for_level(state.level)
        if state.repository is not None:
            state.repository.set_level(state.learner_id, state.level.value, "self_selected")
            for skill in Skill:
                state.repository.save_skill_mastery(state.learner_id, skill.value,
                                                    state.mastery[skill], None)

    def apply_placement(self, state: LearnerState, report: Any) -> None:
        """Initialise mastery from a placement report (assessed skills from their own level).

        A report with no assessed skill (e.g. a retake finished before answering) changes nothing.
        On a retake, a skill the new report could not assess keeps the mastery the learner already
        has; only a learner who was never placed or practised gets the overall level for it.
        """
        from app.placement.engine import placement_to_mastery
        if not report.overall_level:
            state.placement = report.model_dump(mode="json")
            return
        mastery = placement_to_mastery(report)
        established = state.level_source != "estimated" or bool(state.history)
        for skill in Skill:
            if report.skill_levels.get(skill.value) is None and established:
                continue
            state.mastery[skill] = mastery[skill.value]
        state.level = ProficiencyLevel(report.overall_level)
        state.level_source = "placement"
        state.placement = report.model_dump(mode="json")
        if state.repository is not None:
            state.repository.set_level(state.learner_id, state.level.value, "placement")
            for skill in Skill:
                state.repository.save_skill_mastery(state.learner_id, skill.value, state.mastery[skill], None)

    def skill_level(self, state: LearnerState, skill: Skill) -> ProficiencyLevel:
        """Level used to select content for one skill (per-skill, not the overall band)."""
        return level_for_value(state.mastery[skill])

    # ------------------------------------------------------------------ apply a result

    def apply(self, state: LearnerState, activity: Activity, result: AgentResult, *,
              approved: bool) -> dict[str, Any]:
        """Update the learner model for an approved result. Rejected/review results change nothing."""
        before = {s.value: round(v, 4) for s, v in state.mastery.items()}
        if not approved or result.correct is None:
            return {"mastery_updated": False, "before": before, "after": before,
                    "reason": "not Critic-approved" if not approved else "no verdict"}
        if NO_RESPONSE_TAGS & set(result.error_tags):
            # Nothing was written, or no speech was heard (e.g. a silent recording): that says
            # nothing about the learner's ability, so mastery stays as it was.
            return {"mastery_updated": False, "before": before, "after": before, "reason": "no answer given"}
        correct = bool(result.correct)
        skill = activity.skill
        state.mastery[skill] = update_mastery(state.mastery[skill], correct)
        if state.repository is not None:
            state.repository.save_skill_mastery(state.learner_id, skill.value, state.mastery[skill], correct)
        if not correct:
            for tag in result.error_tags:
                state.record_mistake(skill, tag, activity.activity_id)
        for word in activity.vocabulary:
            state.record_vocabulary(word, correct)
        for word in result.vocabulary_difficulties:
            if word not in activity.vocabulary:
                state.record_vocabulary(word, False)
        topic = result.metrics.get("topic") if isinstance(result.metrics, dict) else None
        if topic:
            state.record_grammar(str(topic), correct)
        for tag in result.weakness_tags:
            if tag != topic:
                state.record_grammar(tag, correct)
        previous_level = state.level
        self.refresh_level(state)
        if state.repository is not None:
            state.repository.set_level(state.learner_id, state.level.value, state.level_source)
        return {"mastery_updated": True, "before": before,
                "after": {s.value: round(v, 4) for s, v in state.mastery.items()},
                "level_before": previous_level.value, "level_after": state.level.value,
                "skill": skill.value, "correct": correct}

    # ------------------------------------------------------------------ analysis

    def next_skill(self, state: LearnerState) -> Skill:
        """Recover recurring weaknesses first, otherwise practise the least-mastered skill."""
        weak = state.recurring_weaknesses()
        if weak:
            weak_skills = {item.split(":", 1)[0] for item in weak}
            return next(skill for skill in Skill if skill.value in weak_skills)
        if state.grammar_weaknesses():
            return Skill.grammar
        if state.due_vocabulary():
            return Skill.vocabulary
        return min(SKILL_ORDER, key=lambda skill: state.mastery[skill])

    def summary(self, state: LearnerState) -> dict[str, Any]:
        approved = [e for e in state.history if e.get("approved")]
        by_skill = {s.value: sum(1 for e in approved if e.get("skill") == s.value) for s in Skill}
        accuracy = {}
        for skill in Skill:
            entries = [e for e in approved if e.get("skill") == skill.value and e.get("correct") is not None]
            accuracy[skill.value] = (round(sum(1 for e in entries if e["correct"]) / len(entries), 3)
                                     if entries else None)
        return {
            "learner_id": state.learner_id,
            "level": state.level.value, "level_source": state.level_source,
            "mastery": {s.value: round(v, 4) for s, v in state.mastery.items()},
            "skill_levels": {s.value: level_for_value(v).value for s, v in state.mastery.items()},
            "approved_attempts_by_skill": by_skill,
            "accuracy_by_skill": accuracy,
            "attempts": len(state.history),
            "pending_review": sum(1 for e in state.history if not e.get("approved")),
            "recurring_weaknesses": state.recurring_weaknesses(),
            "grammar_weaknesses": state.grammar_weaknesses(),
            "grammar": state.grammar,
            "vocabulary": {"tracked": len(state.vocabulary), "known": len(state.known_vocabulary()),
                           "due": state.due_vocabulary()},
            "due_reviews": state.due_reviews()[:20],
        }

    def _topic_title(self, topic: str) -> str:
        """Learner-facing name of a grammar topic id (falls back to the id made readable)."""
        for record in self.store.query("grammar"):
            if topic in (record.id, getattr(record, "source_id", None), getattr(record, "topic", None)):
                return f"the grammar topic \"{getattr(record, 'title', None) or record.topic}\""
        return "the grammar topic \"" + topic.split(":")[-1].replace("grammar_", "").replace("_", " ") + "\""

    def recommend(self, state: LearnerState, limit: int = 5) -> list[dict[str, Any]]:
        """Ordered next steps with reasons. Each item names a skill (and sometimes a task/topic)."""
        items: list[dict[str, Any]] = []
        level = state.level.value
        for entry in state.due_reviews()[:3]:
            if entry["item_type"] == "vocabulary":
                items.append({"skill": "vocabulary", "task": "recognise", "priority": "review",
                              "reason": f"Time to review the word {entry['item_id']}.",
                              "item": entry["item_id"]})
            elif entry["item_type"] == "grammar":
                items.append({"skill": "grammar", "topic": entry["item_id"], "priority": "review",
                              "reason": f"Time to review {self._topic_title(entry['item_id'])}."})
        for topic in state.grammar_weaknesses()[:2]:
            if not any(i.get("topic") == topic for i in items):
                items.append({"skill": "grammar", "topic": topic, "priority": "weakness",
                              "reason": f"{self._topic_title(topic).capitalize()} needs more practice (under 60% correct so far)."})
        for label in state.recurring_weaknesses()[:2]:
            skill, tag = label.split(":", 1)
            items.append({"skill": skill, "priority": "weakness",
                          "reason": f"Several recent {skill} answers had {tag.replace('_', ' ')} mistakes."})
        weakest = sorted(Skill, key=lambda s: state.mastery[s])
        for skill in weakest[:2]:
            if not any(i["skill"] == skill.value for i in items):
                available = self.store.tasks(skill.value, level)
                items.append({"skill": skill.value, "priority": "practice",
                              "task": available[0] if available else None,
                              "reason": f"{skill.value.capitalize()} is one of your weakest skills so far "
                                        f"(mastery {state.mastery[skill]:.0%})."})
        strongest = max(Skill, key=lambda s: state.mastery[s])
        if state.mastery[strongest] >= 0.78 and level != "C2":
            next_level = ProficiencyLevel(level)
            levels = list(ProficiencyLevel)
            next_level = levels[min(len(levels) - 1, levels.index(next_level) + 1)]
            items.append({"skill": strongest.value, "level": next_level.value, "priority": "stretch",
                          "reason": f"{strongest.value.capitalize()} is strong; try a {next_level.value} item."})
        out = items[:limit]
        if state.repository is not None:
            state.repository.save_recommendations(state.learner_id, out)
        return out
