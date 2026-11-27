"""Adaptive placement test: four skills, per-skill CEFR estimates, documented scoring.

Method (see ``docs/placement-test.md``):

* **Items** come from the approved content store: keyed reading and listening items, writing
  prompts (rubric-scored by the LLM) and speaking items (read-aloud scored by transcript word
  accuracy, a scenario scored by rubric). The regular agents assess them and the Critic reviews
  every result, exactly as in normal practice, but mastery is **not** updated item by item.
* **Adaptivity** is a one-up / one-down staircase per skill: start at B1, go one level up after a
  correct answer and one down after an incorrect one. **Writing** climbs a ladder instead: one
  word, then a sentence, then a couple of sentences, then longer texts; it stops at the first step
  the learner does not pass, so beginners are never handed a paragraph first.
* **Going back**: the learner may re-answer any earlier or skipped item before finishing. The item
  is assessed again and its result replaces the old one in the estimate (the items that followed
  are not re-chosen). Results are shown only in the final report, never item by item. An item the system cannot judge (no answer
  key match and no LLM) is recorded as *held for review* and leaves the level unchanged.
* **Skill estimate**: every judged item gives one piece of *ability evidence* - the item's level
  when answered correctly, one level below it when answered incorrectly (the learner can work at
  the level below). The estimate is the rounded mean of the evidence from the last ``WINDOW``
  judged items. ``confidence`` falls with the spread of that evidence, with held items and with
  few items.
* **Overall level** = the mean of the assessed skill levels, rounded **down** when the skills
  disagree by two bands or more (a conservative starting point), otherwise rounded to nearest.

Results are *estimated proficiency*, not a certified CEFR assessment.
"""

from __future__ import annotations

import json
import statistics
import random
import uuid
from datetime import datetime, timezone
from typing import Any, Optional

from pydantic import BaseModel, Field

from app.content.models import CEFR_LEVELS
from app.speech import pronunciation
from app.speech.pronunciation import PRONUNCIATION_TASKS
from app.schemas.responses import Activity, HIDDEN_ACTIVITY_FIELDS, Skill
from app.services.learner_model import level_for_value, mastery_for_level
from app.schemas.responses import ProficiencyLevel

PLACEMENT_SKILLS = ("reading", "listening", "writing", "speaking")
ITEMS_PER_SKILL = {"reading": 6, "listening": 6, "writing": 5, "speaking": 5}
START_LEVEL = "B1"
START_LEVELS = {"writing": "A1"}
# Writing ladder: (task, level of the item pool, level a pass shows). A pass moves one step up;
# the first step that is not passed ends the writing section.
WRITING_LADDER = (("write_word", "A1", "A1"),            # one word
                  ("translate_to_arabic", "A2", "A2"),   # one short sentence
                  ("free_writing", "A2", "B1"),          # a couple of sentences
                  ("free_writing", "B1", "B2"),          # a short paragraph
                  ("free_writing", "B2", "C1"))          # a longer text
WINDOW = 4
MIN_ITEMS_FOR_ESTIMATE = 2
# Task rotation per skill (an unavailable task is skipped).
TASK_ORDER = {"reading": ("word_meaning", "read_sentence", "comprehension"),
              "listening": ("listen_and_choose", "listen_and_answer"),  # C2 uses passages
              "writing": ("free_writing",),
              "speaking": ("read_aloud", "read_aloud", "read_aloud", "read_aloud", "scenario")}


class PlacementItem(BaseModel):
    activity_id: str
    skill: str
    level: str
    task: str
    served_at: str
    answer: Optional[str] = None
    transcript: Optional[str] = None
    correct: Optional[bool] = None
    score: Optional[float] = None
    critic_decision: Optional[str] = None
    held_for_review: bool = False
    skipped: bool = False
    evidence: str = ""
    metrics: dict[str, Any] = Field(default_factory=dict)


class SkillProgress(BaseModel):
    skill: str
    level_index: int = CEFR_LEVELS.index(START_LEVEL)
    items: list[PlacementItem] = Field(default_factory=list)
    done: bool = False

    @property
    def answered(self) -> list[PlacementItem]:
        return [i for i in self.items if i.answer is not None or i.transcript is not None or i.skipped]


class SkillEstimate(BaseModel):
    skill: str
    level: Optional[str]
    confidence: float = 0.0
    items: int = 0
    correct: int = 0
    held_for_review: int = 0
    note: str = ""
    levels_visited: list[str] = Field(default_factory=list)


class PlacementReport(BaseModel):
    session_id: str
    learner_id: str
    completed_at: str
    status: str                                   # complete | partial
    overall_level: Optional[str]
    overall_method: str
    skill_levels: dict[str, Optional[str]]
    estimates: dict[str, SkillEstimate]
    strengths: list[str]
    weaknesses: list[str]
    recommended_start: dict[str, str]
    recommendations: list[dict[str, Any]] = Field(default_factory=list)
    explanation: str
    disclaimer: str = ("Estimated proficiency from a short adaptive test, not a certified CEFR "
                       "assessment. Repeat the test later to measure progress.")


class PlacementSession(BaseModel):
    session_id: str
    learner_id: str
    started_at: str
    status: str = "in_progress"                   # in_progress | complete | partial
    skills: dict[str, SkillProgress]
    current_skill: Optional[str] = None
    current_activity_id: Optional[str] = None
    report: Optional[PlacementReport] = None

    def next_skill(self) -> Optional[str]:
        for skill in PLACEMENT_SKILLS:
            if not self.skills[skill].done:
                return skill
        return None


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class PlacementEngine:
    """Owns placement sessions; uses the Supervisor's agents, Critic, STT and repository."""

    def __init__(self, supervisor: Any) -> None:
        self.supervisor = supervisor
        self._sessions: dict[str, PlacementSession] = {}

    # ------------------------------------------------------------------ persistence

    @property
    def repository(self):
        return self.supervisor.memory.repository

    def _save(self, session: PlacementSession) -> None:
        self._sessions[session.session_id] = session
        if self.repository is not None:
            self.repository.save_placement_session(session.session_id, session.learner_id, session.status,
                                                   session.model_dump(mode="json"))

    def get(self, session_id: str) -> PlacementSession:
        session = self._sessions.get(session_id)
        if session is None and self.repository is not None:
            payload = self.repository.load_placement_session(session_id)
            if payload:
                session = PlacementSession.model_validate(payload)
                self._sessions[session_id] = session
        if session is None:
            raise KeyError(f"Unknown placement session '{session_id}'.")
        return session

    def latest_report(self, learner_id: str) -> Optional[PlacementReport]:
        for session in sorted(self._sessions.values(), key=lambda s: s.started_at, reverse=True):
            if session.learner_id == learner_id and session.report is not None:
                return session.report
        if self.repository is not None:
            rows = self.repository.placements(learner_id)
            if rows:
                return PlacementReport.model_validate(rows[0]["report"])
        return None

    # ------------------------------------------------------------------ session flow

    def start(self, learner_id: str) -> dict[str, Any]:
        session = PlacementSession(session_id=uuid.uuid4().hex, learner_id=learner_id, started_at=_now(),
                                   skills={s: SkillProgress(skill=s, level_index=CEFR_LEVELS.index(START_LEVELS.get(s, START_LEVEL)))
                                           for s in PLACEMENT_SKILLS})
        self.supervisor.get_state(learner_id)
        item = self._serve_next(session)
        self._save(session)
        return self._view(session, item)

    def status(self, session_id: str, item_id: Optional[str] = None) -> dict[str, Any]:
        """Current item, or (``item_id``) an earlier item to look at again and re-answer."""
        session = self.get(session_id)
        if item_id and item_id != session.current_activity_id and session.status == "in_progress":
            found = self._find_item(session, item_id)
            activity = self.supervisor.find_activity(item_id) if found else None
            if activity is None:
                raise KeyError(item_id)
            view = self._view(session, activity)
            view["revisiting"] = {"activity_id": item_id, "answer": found.answer,
                                  "skipped": found.skipped}
            return view
        activity = (self.supervisor.find_activity(session.current_activity_id)
                    if session.current_activity_id else None)
        return self._view(session, activity)

    @staticmethod
    def _find_item(session: PlacementSession, activity_id: str) -> Optional[PlacementItem]:
        for progress in session.skills.values():
            for item in progress.items:
                if item.activity_id == activity_id and (item.answer is not None or item.transcript is not None
                                                        or item.skipped):
                    return item
        return None

    def answer(self, session_id: str, activity_id: str, answer: Optional[str] = None,
               transcript: Optional[str] = None, *, audio_bytes: Optional[bytes] = None,
               audio_filename: Optional[str] = None, skip: bool = False) -> dict[str, Any]:
        session = self.get(session_id)
        if session.status != "in_progress":
            raise ValueError("This placement session is already finished.")
        if activity_id != session.current_activity_id:
            earlier = self._find_item(session, activity_id)
            if earlier is None:
                raise ValueError("The answer does not belong to this placement test.")
            activity = self.supervisor.find_activity(activity_id)
            if activity is None:
                raise KeyError(activity_id)
            # Going back: assess the earlier item again; the staircase and next item stay as they are.
            self._grade(session, earlier, activity, answer, transcript, audio_bytes, audio_filename, skip)
            self._save(session)
            return self.status(session_id)
        skill = session.current_skill
        progress = session.skills[skill]
        item = progress.items[-1]
        activity = self.supervisor.find_activity(activity_id)
        if activity is None:
            raise KeyError(activity_id)
        self._grade(session, item, activity, answer, transcript, audio_bytes, audio_filename, skip)
        # Staircase: one up, one down, unchanged when held. Writing: the ladder stops at a miss.
        if item.correct is True:
            progress.level_index = min(len(CEFR_LEVELS) - 1, progress.level_index + 1)
        elif item.correct is False:
            progress.level_index = max(0, progress.level_index - 1)
        if len(progress.items) >= ITEMS_PER_SKILL[skill] or (skill == "writing" and item.correct is not True):
            progress.done = True
        next_item = self._serve_next(session)
        if next_item is None:
            session.status = "complete"
            session.report = self._build_report(session)
            self._apply(session)
        self._save(session)
        return self._view(session, next_item)

    def _grade(self, session: PlacementSession, item: PlacementItem, activity: Activity,
               answer: Optional[str], transcript: Optional[str], audio_bytes: Optional[bytes],
               audio_filename: Optional[str], skip: bool) -> None:
        item.correct, item.held_for_review, item.score, item.critic_decision = None, False, None, None
        asr: dict[str, Any] = {}
        if audio_bytes:
            stt = self.supervisor.stt_service()
            usable, reason = stt.available()
            if not usable:
                from app.speech.stt import STTUnavailable
                raise STTUnavailable(f"Speech recognition is not available: {reason}")
            transcription = stt.transcribe(audio_bytes, audio_filename)
            transcript = transcription.text
            asr = transcription.as_dict()
            asr.pop("segments", None)
            if activity.task in PRONUNCIATION_TASKS:
                phonemes = pronunciation.recognise(audio_bytes)
                if phonemes is not None:
                    asr["phonemes"] = phonemes
        item.answer = answer
        item.transcript = transcript
        item.skipped = bool(skip) or not ((answer or "").strip() or (transcript or "").strip())
        if item.skipped:
            item.correct, item.evidence = False, "No answer was given (counted as incorrect)."
        else:
            state = self.supervisor.get_state(session.learner_id)
            agent = self.supervisor.agents[activity.skill]
            # Same bounded Critic revision loop as the practice graph: when the Critic asks for a
            # revision (e.g. the two AI opinions disagree), the agent reassesses with its notes.
            revisions, note = 0, None
            while True:
                result = agent.assess(activity, answer, None, transcript, state,
                                      {"asr": asr, "revision_note": note, "revision": revisions})
                report = self.supervisor.critic.review(
                    result, activity, answer=answer or transcript,
                    revisions_left=self.supervisor.max_revisions - revisions)
                if not report.revision_requested or revisions >= self.supervisor.max_revisions:
                    break
                revisions, note = revisions + 1, report.revision_instructions
            approved = report.decision.value == "approved"
            item.critic_decision = report.decision.value
            item.score = result.score
            item.evidence = result.evidence[:300]
            item.metrics = {k: v for k, v in result.metrics.items() if k in
                            ("wer", "word_accuracy", "task_completed", "words", "topic", "pronunciation_score")}
            if approved and result.correct is not None:
                item.correct = bool(result.correct)
            else:
                item.correct, item.held_for_review = None, True

    def finish(self, session_id: str) -> dict[str, Any]:
        """Finish early: skills with too few answers get no estimate."""
        session = self.get(session_id)
        if session.status == "in_progress":
            for progress in session.skills.values():
                progress.done = True
            if session.current_activity_id and session.skills[session.current_skill].items \
                    and session.skills[session.current_skill].items[-1].answer is None \
                    and session.skills[session.current_skill].items[-1].transcript is None \
                    and not session.skills[session.current_skill].items[-1].skipped:
                session.skills[session.current_skill].items.pop()  # unanswered item does not count
            session.current_activity_id, session.current_skill = None, None
            session.status = "partial"
            session.report = self._build_report(session)
            self._apply(session)
            self._save(session)
        return self._view(session, None)

    # ------------------------------------------------------------------ item selection

    def _serve_next(self, session: PlacementSession) -> Optional[Activity]:
        skill = session.next_skill()
        while skill is not None:
            progress = session.skills[skill]
            activity = self._pick(skill, progress, session.session_id)
            if activity is None:
                progress.done = True
                skill = session.next_skill()
                continue
            level = activity.level.value
            if skill == "writing" and len(progress.items) < len(WRITING_LADDER):
                level = WRITING_LADDER[len(progress.items)][2]
            progress.items.append(PlacementItem(activity_id=activity.activity_id, skill=skill,
                                                level=level, task=activity.task or "",
                                                served_at=_now()))
            session.current_skill, session.current_activity_id = skill, activity.activity_id
            return activity
        session.current_skill, session.current_activity_id = None, None
        return None

    def _pick(self, skill: str, progress: SkillProgress, session_id: str = "") -> Optional[Activity]:
        """Next item for ``skill``: the preferred task at the learner's current level, chosen at random
        among the items not yet served (seeded by the session, so each test differs but a reloaded
        session stays consistent). Falls back to other tasks, then neighbouring levels."""
        agent = self.supervisor.agents[Skill(skill)]
        served = {i.activity_id for i in progress.items}
        if skill == "writing":
            return self._pick_writing(agent, progress, served, session_id)
        order = TASK_ORDER[skill]
        preferred = order[len(progress.items) % len(order)]
        level = CEFR_LEVELS[progress.level_index]
        # Try the preferred task at the target level, then other tasks, then neighbouring levels.
        for level_index in self._level_search(progress.level_index):
            lvl = CEFR_LEVELS[level_index]
            for task in (preferred, *[t for t in order if t != preferred]):
                pool = [a for a in agent.pool(lvl, task=task) if a.activity_id not in served
                        and self._usable(a)]
                if pool:
                    rng = random.Random(f"{session_id}:{skill}:{len(progress.items)}")
                    return rng.choice(pool)
        return None

    def _pick_writing(self, agent: Any, progress: SkillProgress, served: set[str],
                      session_id: str) -> Optional[Activity]:
        step = len(progress.items)
        if step >= len(WRITING_LADDER) or (progress.items and progress.items[-1].correct is not True):
            return None
        task, pool_level, _ = WRITING_LADDER[step]
        start = CEFR_LEVELS.index(pool_level)
        for level_index in self._level_search(start):
            pool = [a for a in agent.pool(CEFR_LEVELS[level_index], task=task)
                    if a.activity_id not in served]
            if pool:
                return random.Random(f"{session_id}:writing:{step}").choice(pool)
        return None

    @staticmethod
    def _level_search(index: int) -> list[int]:
        order = [index]
        for step in range(1, len(CEFR_LEVELS)):
            for candidate in (index - step, index + step):
                if 0 <= candidate < len(CEFR_LEVELS):
                    order.append(candidate)
        return order

    def _usable(self, activity: Activity) -> bool:
        if activity.task in ("free_writing", "scenario"):
            return True  # rubric tasks; held for review when no LLM is configured
        if activity.task in ("read_aloud", "repeat_after_audio"):
            return bool(activity.expected_answer)
        return bool(activity.expected_answer) and bool(activity.choices)  # objective items only

    # ------------------------------------------------------------------ scoring

    def estimate(self, progress: SkillProgress) -> SkillEstimate:
        answered = progress.answered
        correct = sum(1 for i in answered if i.correct)
        held = sum(1 for i in answered if i.held_for_review)
        visited = [CEFR_LEVELS.index(i.level) for i in answered]
        judged = [i for i in answered if i.correct is not None]
        if progress.skill == "writing" and answered and answered[-1].held_for_review:
            # The ladder stopped at an item nobody could score: the passes before it are only a
            # lower bound, so no estimate rather than one that is too low.
            return SkillEstimate(skill=progress.skill, level=None, confidence=0.0, items=len(answered),
                                 correct=correct, held_for_review=held,
                                 note="the last writing answer is held for review (no AI available to score it)",
                                 levels_visited=[CEFR_LEVELS[v] for v in visited])
        if len(judged) == 1 and judged[0].correct is False and judged[0].level == CEFR_LEVELS[0]:
            return SkillEstimate(skill=progress.skill, level=CEFR_LEVELS[0], confidence=0.6,
                                 items=len(answered), correct=correct, held_for_review=held,
                                 note="the first, easiest item was not passed",
                                 levels_visited=[CEFR_LEVELS[v] for v in visited])
        if len(judged) < MIN_ITEMS_FOR_ESTIMATE:
            note = ("not enough judged items" if answered else "no items answered")
            if held and len(judged) < MIN_ITEMS_FOR_ESTIMATE:
                note = f"{held} item(s) held for review (no LLM available to score free production)"
            return SkillEstimate(skill=progress.skill, level=None, confidence=0.0, items=len(answered),
                                 correct=correct, held_for_review=held, note=note,
                                 levels_visited=[CEFR_LEVELS[v] for v in visited])
        levels = [CEFR_LEVELS.index(i.level) for i in judged]
        results = [bool(i.correct) for i in judged]
        all_evidence = [max(0, lvl - (0 if ok else 1)) for lvl, ok in zip(levels, results)]
        if all(results):
            # Never failed: the learner is at least at the highest level passed.
            evidence = [max(levels)]
        elif not any(results):
            evidence = [max(0, min(levels) - 1)]
        else:
            # Staircase rule: the early items every strong (or weak) learner gets right (or wrong)
            # carry little information; estimate from the first reversal onwards.
            first_change = next(k for k in range(1, len(results)) if results[k] != results[k - 1])
            evidence = all_evidence[first_change - 1:][-WINDOW:]
        mean = statistics.mean(evidence)
        spread = statistics.pstdev(evidence) if len(evidence) > 1 else 0.0
        level = CEFR_LEVELS[min(len(CEFR_LEVELS) - 1, int(round(mean)))]
        confidence = max(0.1, min(0.95, 0.9 - 0.25 * spread - 0.1 * held
                                  - 0.1 * max(0, MIN_ITEMS_FOR_ESTIMATE + 1 - len(judged))))
        return SkillEstimate(skill=progress.skill, level=level, confidence=round(confidence, 2),
                             items=len(answered), correct=correct, held_for_review=held,
                             note=f"mean ability evidence {mean:.2f} over the last {len(evidence)} judged items",
                             levels_visited=[CEFR_LEVELS[v] for v in visited])

    def _build_report(self, session: PlacementSession) -> PlacementReport:
        estimates = {skill: self.estimate(progress) for skill, progress in session.skills.items()}
        assessed = {s: e for s, e in estimates.items() if e.level is not None}
        if assessed:
            indices = [CEFR_LEVELS.index(e.level) for e in assessed.values()]
            mean = statistics.mean(indices)
            disagree = max(indices) - min(indices) >= 2
            overall_index = int(mean) if disagree else int(round(mean))
            overall = CEFR_LEVELS[overall_index]
            method = (f"mean of {len(assessed)} assessed skill levels ({mean:.2f}), "
                      + ("rounded down because the skills differ by two bands or more"
                         if disagree else "rounded to the nearest band"))
        else:
            overall, overall_index, method = None, None, "no skill could be assessed"
        strengths = [s for s, e in assessed.items() if overall_index is not None and CEFR_LEVELS.index(e.level) > overall_index]
        weaknesses = [s for s, e in assessed.items() if overall_index is not None and CEFR_LEVELS.index(e.level) < overall_index]
        unassessed = [s for s, e in estimates.items() if e.level is None]
        start = {s: (e.level or overall or "A1") for s, e in estimates.items()}
        lines = []
        for s, e in estimates.items():
            if e.level:
                lines.append(f"{s.capitalize()}: estimated {e.level} (confidence {e.confidence:.0%}; "
                             f"{e.correct}/{e.items} correct; levels visited {' '.join(e.levels_visited)}).")
            else:
                lines.append(f"{s.capitalize()}: not estimated - {e.note}.")
        if overall:
            lines.append(f"Overall starting level {overall}: {method}.")
        if unassessed:
            lines.append("Skills without an estimate start at the overall level until practised.")
        return PlacementReport(session_id=session.session_id, learner_id=session.learner_id,
                               completed_at=_now(), status=session.status, overall_level=overall,
                               overall_method=method, skill_levels={s: e.level for s, e in estimates.items()},
                               estimates=estimates, strengths=strengths, weaknesses=weaknesses,
                               recommended_start=start, explanation=" ".join(lines))

    def _apply(self, session: PlacementSession) -> None:
        """Initialise the learner profile from the report; the Supervisor reads it from state."""
        report = session.report
        assert report is not None
        state = self.supervisor.get_state(session.learner_id)
        self.supervisor.progress.apply_placement(state, report)
        report.recommendations = self.supervisor.progress.recommend(state)
        if self.repository is not None:
            self.repository.save_placement_result(session.session_id, session.learner_id,
                                                  report.model_dump(mode="json"))

    # ------------------------------------------------------------------ views

    def _view(self, session: PlacementSession, activity: Optional[Activity]) -> dict[str, Any]:
        answered = sum(len(p.answered) for p in session.skills.values())
        total = sum(ITEMS_PER_SKILL.values())
        return {
            "session_id": session.session_id, "learner_id": session.learner_id, "status": session.status,
            "current_skill": session.current_skill,
            "progress": {"answered": answered, "planned": total,
                         "by_skill": {s: {"answered": len(p.answered), "planned": ITEMS_PER_SKILL[s],
                                          "done": p.done, "current_level": CEFR_LEVELS[p.level_index]}
                                      for s, p in session.skills.items()}},
            "items": [{"number": n, "activity_id": i.activity_id, "skill": i.skill,
                       "status": ("current" if i.activity_id == session.current_activity_id
                                  and i.answer is None and i.transcript is None and not i.skipped
                                  else "skipped" if i.skipped else "answered")}
                      for n, i in enumerate(sorted((i for p in session.skills.values() for i in p.items),
                                                   key=lambda i: i.served_at), start=1)],
            "activity": activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS) if activity else None,
            "report": session.report.model_dump(mode="json") if session.report else None,
        }


def placement_to_mastery(report: PlacementReport) -> dict[str, float]:
    """Mastery priors from a report (assessed skills from their level, others from the overall)."""
    fallback = report.overall_level or "A1"
    mastery = {}
    for skill in Skill:
        level = report.skill_levels.get(skill.value) or fallback
        mastery[skill.value] = mastery_for_level(ProficiencyLevel(level))
    return mastery
