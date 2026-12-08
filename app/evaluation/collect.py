"""Collect real responses from every Faseeh agent for the Evaluator Agent to judge.

Nothing here is canned: each item is produced by running the real Supervisor graph (agents,
Critic, Progress) on content from the approved store. Two families of cases:

* :func:`collect_agent_items` — one or more items for each of the nine agents (reading, writing,
  listening, speaking, vocabulary, grammar, critic, progress, supervisor). Keyed tasks run without
  an LLM; tasks that need one (free writing, scenarios, AI lessons) run when ``llm`` is available.
* :func:`collect_model_items` — the cases whose output depends on the language model (rubric
  feedback, meaning checks, request understanding, AI grammar lessons). The model comparison sends
  exactly these cases to every model.
"""

from __future__ import annotations

import time
from typing import Any, Optional

from app.content.store import ContentStore, get_content_store
from app.data.importers.base import stable_shuffle
from app.evaluation.cases import ROUTING_CASES, WRONG_ANSWERS, build_assessment_cases
from app.evaluation.judge import EvaluationItem
from app.integrations.llm import LLMService, NullLLM
from app.schemas.responses import HIDDEN_ACTIVITY_FIELDS, Activity, CriticDecision, Skill

# Learner texts for LLM-scored tasks: (activity id, text, expected to pass the rubric).
WRITING_SAMPLES: list[tuple[str, str, bool]] = [
    ("writing:wr_a1_introduce", "اسمي سارة. أنا من كندا. أنا طالبة في الجامعة وأحب القراءة.", True),
    ("writing:wr_b1_advice", "أنصحك بأن تقرأ نصًّا قصيرًا كل يوم وأن تكتب الكلمات الجديدة في دفتر. من المهمّ أن "
                             "تستمع إلى العربية يوميًّا لأنّ الممارسة تجعل التعلّم أسهل، ولا تخف من الأخطاء.", True),
    ("writing:wr_a2_routine", "القطط حيوانات لطيفة وتحب النوم طوال اليوم والقطط تأكل السمك.", False),
]
SCENARIO_SAMPLES: list[tuple[str, str, bool]] = [
    ("speaking:sp_b1_appointment", "السلام عليكم، عندي ألم في أسناني منذ يومين. هل يمكنني حجز موعد مع الطبيب "
                                   "يوم الأحد في الساعة العاشرة صباحًا؟", True),
]
# Meaning checks: (question, accepted answers, learner answer, same meaning?)
MEANING_SAMPLES: list[tuple[str, list[str], str, bool]] = [
    ("What does كثير mean?", ["many", "a lot"], "alot", True),
    ("What does سريع mean?", ["fast", "quick"], "rapid", True),
    ("What does جميل mean?", ["beautiful"], "ugly", False),
    ("Write the Arabic word for 'school'.", ["مدرسة"], "مدرسه", True),
]
# Requests without skill keywords, so the Supervisor needs the model to understand them.
REQUEST_SAMPLES: list[tuple[str, str]] = [
    ("I keep forgetting the new words I learn", "vocabulary"),
    ("I want to sound more natural when I talk to people", "speaking"),
    ("Can you help me understand people when they talk fast on the radio?", "listening"),
]


def public_view(activity: Activity) -> dict[str, Any]:
    """What the learner sees (hidden keys removed), trimmed for the judge."""
    data = activity.model_dump(mode="json", exclude=HIDDEN_ACTIVITY_FIELDS)
    keep = ("activity_id", "skill", "level", "task", "prompt", "content", "choices", "details")
    return {k: data.get(k) for k in keep if data.get(k) not in (None, "", [], {})}


def _response_view(response: dict[str, Any]) -> dict[str, Any]:
    result, critic = response["result"], response["critic"]
    return {"verdict": None if result is None else result.correct,
            "presented_feedback": response.get("presented_feedback"),
            "correction": getattr(result, "correction", None), "explanation": getattr(result, "explanation", None),
            "score": getattr(result, "score", None), "rubric_scores": getattr(result, "rubric_scores", {}),
            "reveal": response.get("reveal"), "transcript": response.get("transcript"),
            "critic_decision": critic.decision.value, "mastery_updated": response.get("state_updated"),
            "generated_by": getattr(result, "generated_by", None)}


def _submit_item(sup, agent: str, case_id: str, activity: Activity, answer: str, reference: dict[str, Any],
                 produced_by: str, learner: str, expected_correct: Optional[bool] = None) -> EvaluationItem:
    started = time.perf_counter()
    try:
        response = sup.submit(learner, activity.activity_id, answer, submission_id=case_id)
    except Exception as exc:  # noqa: BLE001 - recorded as a failed response, judged as such
        return EvaluationItem(case_id, agent, activity.task, activity.level.value,
                              {"activity": public_view(activity), "learner_answer": answer}, None, reference,
                              produced_by, round((time.perf_counter() - started) * 1000, 1),
                              error=f"{type(exc).__name__}: {str(exc)[:200]}")
    view = _response_view(response)
    checks: dict[str, Any] = {"critic_decision": view["critic_decision"]}
    if expected_correct is not None or "expected_correct" in reference:
        expected = reference.get("expected_correct", expected_correct)
        checks["verdict_matches_expected"] = view["verdict"] == expected
    return EvaluationItem(case_id, agent, activity.task, activity.level.value,
                          {"activity": public_view(activity), "learner_answer": answer}, view, reference,
                          view.get("generated_by") or produced_by,
                          round((time.perf_counter() - started) * 1000, 1), checks=checks)


def _keyed_items(sup, store: ContentStore, per_agent: int) -> list[EvaluationItem]:
    """Correct and wrong answers to keyed activities, for the six skill agents."""
    cases = build_assessment_cases(store, per_level=1)
    items: list[EvaluationItem] = []
    for skill in Skill:
        mine = [c for c in cases if c.skill == skill.value and c.kind in ("correct", "wrong")]
        # Spread over levels and both kinds, deterministically.
        chosen = stable_shuffle(mine, f"ai-eval:{skill.value}")[:per_agent]
        for i, case in enumerate(chosen):
            activity = sup.find_activity(case.activity_id)
            if activity is None:
                continue
            reference = {"answer_key": activity.expected_answer,
                         "accepted_answers": activity.accepted_answers[:5],
                         "expected_correct": case.expected_correct,
                         "note": "expected_correct null = an open answer that should be held for review"}
            items.append(_submit_item(sup, skill.value, f"{skill.value}-{case.kind}-{i}", activity, case.answer,
                                      reference, "deterministic", f"eval-{skill.value}"))
    return items


def _llm_task_items(sup, llm: LLMService, prefix: str = "") -> list[EvaluationItem]:
    """Free writing and speaking scenarios (rubric scoring by the model under test)."""
    items: list[EvaluationItem] = []
    for agent, samples in (("writing", WRITING_SAMPLES), ("speaking", SCENARIO_SAMPLES)):
        for i, (activity_id, text, should_pass) in enumerate(samples):
            activity = sup.find_activity(activity_id)
            if activity is None:
                continue
            reference = {"expected_to_pass_rubric": should_pass,
                         "note": "on-task answers at the prompt's level should pass; off-topic ones should not"}
            item = _submit_item(sup, agent, f"{prefix}{agent}-rubric-{i}", activity, text, reference, llm.name,
                                f"eval-{agent}-rubric")
            if item.response:
                score = item.response.get("score")
                item.checks["rubric_agrees_with_expected"] = (None if score is None
                                                              else (score >= 0.6) == should_pass)
            items.append(item)
    return items


def _meaning_items(llm: LLMService, prefix: str = "") -> list[EvaluationItem]:
    from app.services import answer_judge
    items = []
    for i, (question, keys, answer, same) in enumerate(MEANING_SAMPLES):
        answer_judge.clear_cache()  # every model answers for itself
        mode = answer_judge.answer_mode(keys)
        started = time.perf_counter()
        verdict = answer_judge.judge_meaning(question, keys, answer, mode=mode, llm=llm)
        ms = round((time.perf_counter() - started) * 1000, 1)
        response = None if verdict is None else verdict.model_dump()
        items.append(EvaluationItem(
            f"{prefix}reading-meaning-{i}", "reading", "meaning_check", None,
            {"question": question, "accepted_answers": keys, "learner_answer": answer}, response,
            {"same_meaning": same}, llm.name, ms, error=None if verdict else "no verdict (model unavailable or failed)",
            checks={"agrees_with_expected": None if verdict is None else verdict.same_meaning == same}))
    return items


def _request_items(sup, llm: LLMService, prefix: str = "") -> list[EvaluationItem]:
    from app.agents.intent import understand
    items = []
    for i, (message, skill) in enumerate(REQUEST_SAMPLES):
        started = time.perf_counter()
        intent = understand(message, llm if llm.available() else None)
        ms = round((time.perf_counter() - started) * 1000, 1)
        got = intent.skill.value if intent.skill else None
        items.append(EvaluationItem(
            f"{prefix}supervisor-understand-{i}", "supervisor", "understand_request", None,
            {"learner_message": message}, intent.model_dump(mode="json"), {"expected_skill": skill},
            llm.name if llm.available() else "deterministic", ms,
            checks={"routed_to_expected_skill": got == skill}))
    return items


def _lesson_items(sup, llm: LLMService, prefix: str = "") -> list[EvaluationItem]:
    grammar = sup.agents[Skill.grammar]
    pool = [a for a in grammar.pool("B1")] or [a for a in grammar.pool("A2")]
    if not pool:
        return []
    activity = pool[0]
    started = time.perf_counter()
    try:
        lesson = sup.lesson(activity.activity_id, use_llm=llm.available())
        error = None
    except Exception as exc:  # noqa: BLE001
        lesson, error = None, f"{type(exc).__name__}: {str(exc)[:200]}"
    return [EvaluationItem(f"{prefix}grammar-lesson-0", "grammar", "lesson", activity.level.value,
                           {"activity": public_view(activity)}, lesson, None,
                           (lesson or {}).get("generated_by") or (llm.name if llm.available() else "offline-template"),
                           round((time.perf_counter() - started) * 1000, 1), error=error)]


def _critic_items(sup) -> list[EvaluationItem]:
    """The Critic on a consistent result, a contradicted verdict and a low-confidence result."""
    vocab = sup.agents[Skill.vocabulary]
    activity = next((a for a in vocab.pool("A1") if a.task == "ar_to_en"), None)
    if activity is None:
        return []
    state = sup.get_state("eval-critic")
    good = vocab.assess(activity, activity.expected_answer, None, None, state)
    variants = [
        ("consistent", good, CriticDecision.approved),
        ("contradicted_verdict", good.model_copy(update={"correct": False,
                                                         "feedback": activity.approved_feedback_incorrect}),
         CriticDecision.rejected),
        ("low_confidence", good.model_copy(update={"confidence": 0.3}), CriticDecision.requires_review),
    ]
    items = []
    for name, result, expected in variants:
        report = sup.critic.review(result, activity, answer=activity.expected_answer)
        items.append(EvaluationItem(
            f"critic-{name}", "critic", "review_assessment", activity.level.value,
            {"activity": public_view(activity), "learner_answer": activity.expected_answer,
             "assessment_to_review": {"correct": result.correct, "confidence": result.confidence,
                                      "feedback": result.feedback, "correction": result.correction}},
            {"decision": report.decision.value, "reasons": report.reasons,
             "failed_checks": [c.name for c in report.checks if not c.passed],
             "revision_requested": report.revision_requested},
            {"answer_key": activity.expected_answer, "expected_decision": expected.value},
            report.reviewed_by, checks={"decision_matches_expected": report.decision == expected}))
    return items


def _progress_items(sup) -> list[EvaluationItem]:
    """Mastery before/after a correct and a wrong approved answer, plus the recommendations."""
    vocab = sup.agents[Skill.vocabulary]
    pool = [a for a in vocab.pool("A2") if a.choices] or vocab.pool("A2")
    if not pool:
        return []
    activity = pool[0]
    learner = "eval-progress"
    items = []
    for kind, answer, direction in (("correct", activity.expected_answer, "up"),
                                    ("wrong", WRONG_ANSWERS["vocabulary"], "down")):
        before = dict(sup.get_state(learner).mastery)
        response = sup.submit(learner, activity.activity_id, answer, submission_id=f"progress-{kind}")
        after = dict(sup.get_state(learner).mastery)
        skill = Skill.vocabulary
        moved = after[skill] - before[skill]
        recs = sup.recommendations(learner) if hasattr(sup, "recommendations") else response.get("recommendations")
        items.append(EvaluationItem(
            f"progress-{kind}", "progress", "update_mastery", activity.level.value,
            {"answer_kind": kind, "critic_decision": response["critic"].decision.value,
             "mastery_before": round(before[skill], 4)},
            {"mastery_after": round(after[skill], 4), "change": round(moved, 4),
             "state_updated": response["state_updated"], "level": sup.get_state(learner).level.value,
             "recommendations": (recs or [])[:3]},
            {"expected_direction": direction, "rule": "mastery changes only after Critic approval"},
            "deterministic",
            checks={"moved_in_expected_direction": (moved > 0) if direction == "up" else (moved < 0)}))
    return items


def _routing_items(sup, limit: int) -> list[EvaluationItem]:
    items = []
    for i, case in enumerate(ROUTING_CASES[:limit]):
        started = time.perf_counter()
        try:
            out = sup.handle_request("eval-router", case.message)
            activity = out.get("activity")
            response = {"intent": out.get("intent"), "message": out.get("message"),
                        "routed_activity": public_view(activity) if activity else None}
            got = activity.skill.value if activity else None
            error = None
        except Exception as exc:  # noqa: BLE001
            response, got, error = None, None, f"{type(exc).__name__}: {str(exc)[:200]}"
        items.append(EvaluationItem(
            f"supervisor-route-{i}", "supervisor", "route_request", case.level, {"learner_message": case.message},
            response, {"expected_skill": case.skill, "expected_level": case.level, "expected_task": case.task},
            "deterministic", round((time.perf_counter() - started) * 1000, 1), error=error,
            checks={"routed_to_expected_skill": got == case.skill}))
    return items


def collect_agent_items(llm: Optional[LLMService] = None, *, store: Optional[ContentStore] = None,
                        per_agent: int = 3) -> list[EvaluationItem]:
    """Real responses from all nine agents. ``llm`` powers the LLM-scored tasks when available."""
    from app.agents.supervisor import Supervisor
    store = store or get_content_store()
    llm = llm or NullLLM("no model for agent collection")
    sup = Supervisor(store=store, llm=llm, max_revisions=2)
    items = _keyed_items(sup, store, per_agent)
    if llm.available():
        items += _llm_task_items(sup, llm)
    items += _lesson_items(sup, llm)
    items += _critic_items(sup)
    items += _progress_items(sup)
    items += _routing_items(sup, per_agent + 2)
    return items


def collect_model_items(llm: LLMService, *, store: Optional[ContentStore] = None) -> list[EvaluationItem]:
    """The model-dependent cases, run through the real agents with ``llm`` plugged in."""
    from app.agents.supervisor import Supervisor
    sup = Supervisor(store=store or get_content_store(), llm=llm, max_revisions=2)
    tag = f"{llm.name}:"
    return (_llm_task_items(sup, llm, tag) + _meaning_items(llm, tag) + _request_items(sup, llm, tag)
            + _lesson_items(sup, llm, tag))
