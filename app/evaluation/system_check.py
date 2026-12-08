"""System functionality evaluation: Working / Partially Working / Not Working.

Reuses the existing benchmark sections (:mod:`app.evaluation.runner`) for agents, routing, the
Critic and the graph revision loop, and adds checks for progress tracking, error handling and
whether each language model answers. Every status comes from a check that ran just now.
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Optional

WORKING, PARTIAL, NOT_WORKING = "Working", "Partially Working", "Not Working"


@dataclass
class Check:
    area: str
    status: str
    detail: str
    evidence: dict[str, Any] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def status_for(passed: int, total: int, partial_from: float = 0.75) -> str:
    if total == 0:
        return NOT_WORKING
    rate = passed / total
    return WORKING if rate == 1 else PARTIAL if rate >= partial_from else NOT_WORKING


def _agent_checks(report) -> list[Check]:
    checks = []
    per_skill = report.sections.get("assessment", {}).get("per_skill", {})
    for skill, row in sorted(per_skill.items()):
        accuracy = row.get("verdict_accuracy") or 0.0
        cases, errors = row.get("cases", 0), row.get("errors", 0)
        if errors == 0 and accuracy == 1.0 and cases:
            status = WORKING
        elif accuracy >= 0.75 and errors <= max(1, cases // 10):
            status = PARTIAL
        else:
            status = NOT_WORKING
        checks.append(Check(f"agent:{skill}", status, f"{cases} answers graded, verdict accuracy {accuracy}, "
                            f"{errors} errors, Critic approval {row.get('critic_approval_rate')}", row))
    return checks


def _communication_check(report) -> Check:
    loop = report.sections.get("graph_revision_loop", {})
    nodes = loop.get("nodes", [])
    required = ["load_learner", "resolve_activity", "assess", "critic", "finalize", "update_progress", "recommend"]
    present = [n for n in required if n in nodes]
    passed = len(present) + int(bool(loop.get("passed")))
    return Check("agent_communication", status_for(passed, len(required) + 1),
                 f"graph passed through {len(present)}/{len(required)} required nodes; Critic revision loop "
                 f"{'worked' if loop.get('passed') else 'failed'} ({loop.get('revisions')} revision, "
                 f"final {loop.get('final_decision')})", {"nodes": nodes})


def _routing_check(report) -> Check:
    r = report.sections.get("routing", {})
    accuracy = r.get("skill_accuracy") or 0.0
    cases = r.get("cases", 0)
    return Check("supervisor_routing", status_for(round(accuracy * cases), cases, 0.8),
                 f"skill accuracy {accuracy} on {cases} requests (level {r.get('level_accuracy')}, "
                 f"task {r.get('task_accuracy')})", r)


def _critic_check(report) -> Check:
    c = report.sections.get("critic_logic", {})
    return Check("critic_evaluation", status_for(c.get("passed", 0), c.get("total", 0), 0.8),
                 f"{c.get('passed')}/{c.get('total')} Critic behaviours correct", c.get("checks", {}))


def _progress_check(report, supervisor) -> Check:
    from app.schemas.responses import Skill
    from app.evaluation.cases import WRONG_ANSWERS
    results: dict[str, bool] = {}
    vocab = supervisor.agents[Skill.vocabulary]
    activity = next((a for a in vocab.pool("A2") if a.choices), None)
    if activity is None:
        return Check("progress_tracking", NOT_WORKING, "no vocabulary activity to test with")
    learner = "syscheck-progress"
    m0 = supervisor.get_state(learner).mastery[Skill.vocabulary]
    supervisor.submit(learner, activity.activity_id, activity.expected_answer, submission_id="sys-1")
    m1 = supervisor.get_state(learner).mastery[Skill.vocabulary]
    supervisor.submit(learner, activity.activity_id, WRONG_ANSWERS["vocabulary"], submission_id="sys-2")
    m2 = supervisor.get_state(learner).mastery[Skill.vocabulary]
    supervisor.submit(learner, activity.activity_id, "", submission_id="sys-3")
    m3 = supervisor.get_state(learner).mastery[Skill.vocabulary]
    results["rises_after_correct"] = m1 > m0
    results["falls_after_wrong"] = m2 < m1
    results["unchanged_for_empty_answer"] = abs(m3 - m2) < 1e-9
    results["history_recorded"] = len(supervisor.get_state(learner).history) >= 3
    violations = report.sections.get("assessment", {}).get("mastery_policy_violations", 0)
    results["no_mastery_policy_violations"] = violations == 0
    return Check("progress_tracking", status_for(sum(results.values()), len(results)),
                 f"{sum(results.values())}/{len(results)} progress rules held "
                 f"(mastery {m0:.3f} → {m1:.3f} → {m2:.3f} → {m3:.3f}; policy violations {violations})", results)


def _error_handling_check(store) -> Check:
    """Failures must be handled, never crash the request or change mastery by accident."""
    from app.agents.supervisor import Supervisor
    from app.integrations.llm import LLMError, MockLLM, NullLLM
    from app.schemas.responses import Skill
    from app.speech.stt import STTUnavailable
    results: dict[str, bool] = {}
    sup = Supervisor(store=store, llm=NullLLM("syscheck"), max_revisions=2)
    try:
        sup.submit("syscheck-errors", "no-such-activity", "x")
        results["unknown_activity_rejected"] = False
    except (KeyError, LookupError):
        results["unknown_activity_rejected"] = True
    free = next((a for a in sup.agents[Skill.writing].pool("A2") if a.task == "free_writing"), None)
    text = "أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة كل يوم."
    if free is not None:
        out = sup.submit("syscheck-errors", free.activity_id, text, submission_id="no-llm")
        results["no_llm_held_for_review"] = (out["result"].correct is None
                                             and out["critic"].decision.value == "requires_review"
                                             and not out["state_updated"])
        failing = MockLLM({"RubricEvaluation": LLMError("simulated model failure"),
                           "SecondOpinion": LLMError("simulated model failure")})
        sup_fail = Supervisor(store=store, llm=failing, max_revisions=2)
        out = sup_fail.submit("syscheck-errors", free.activity_id, text, submission_id="llm-fails")
        results["model_failure_held_for_review"] = out["result"].correct is None and not out["state_updated"]

    class _OffSTT:
        name = "off"

        def available(self):
            return False, "switched off for the check"

        def transcribe(self, data, filename=None):  # pragma: no cover - never reached
            raise AssertionError

    sup_stt = Supervisor(store=store, llm=NullLLM("syscheck"), stt=_OffSTT())
    speaking = next((a for a in sup_stt.agents[Skill.speaking].pool("A1") if a.task == "read_aloud"), None)
    if speaking is not None:
        try:
            sup_stt.submit("syscheck-errors", speaking.activity_id, None, audio_bytes=b"RIFF" + b"\0" * 4000,
                           audio_filename="a.wav")
            results["speech_unavailable_reported"] = False
        except STTUnavailable:
            results["speech_unavailable_reported"] = True
        except Exception as exc:  # noqa: BLE001 - a clear error of another type still counts as handled
            results["speech_unavailable_reported"] = "not available" in str(exc).lower()
    return Check("error_handling", status_for(sum(results.values()), len(results)),
                 f"{sum(results.values())}/{len(results)} failure cases handled safely", results)


def model_check(spec: str, llm) -> Check:
    """Does the model answer a tiny structured request? Not configured = Not Working (with the reason)."""
    from pydantic import BaseModel

    from app.integrations.llm import LLMError

    class Ping(BaseModel):
        ok: bool

    if not llm.available():
        return Check(f"model:{spec}", NOT_WORKING, getattr(llm, "reason", "not configured"))
    try:
        reply = llm.generate_json('Reply with {"ok": true}.', Ping, system="Return JSON only.", temperature=0.0)
        return Check(f"model:{spec}", WORKING if reply.ok else PARTIAL, f"{llm.name} answered a structured request",
                     llm.usage.as_dict())
    except LLMError as exc:
        return Check(f"model:{spec}", NOT_WORKING, f"{llm.name}: {str(exc)[:200]}")


def run_system_checks(models: Optional[dict[str, Any]] = None, *, per_level: int = 2) -> dict[str, Any]:
    """Run every functional check. ``models`` maps a spec ('gemini', 'claude') to its LLM service."""
    from datetime import datetime, timezone

    from app.agents.supervisor import Supervisor
    from app.content.store import get_content_store
    from app.evaluation import runner
    from app.evaluation.cases import build_assessment_cases
    from app.integrations.llm import NullLLM, set_llm

    store = get_content_store()
    report = runner.Report(generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                           mode="system", content={})
    set_llm(NullLLM("system check offline"))
    try:
        supervisor = Supervisor(store=store, max_revisions=2)
        runner.eval_routing(report)
        runner.eval_assessment(report, supervisor, build_assessment_cases(store, per_level))
        runner.eval_critic_logic(report, supervisor)
        runner.eval_graph_revision(report)
        checks = _agent_checks(report)
        checks += [_communication_check(report), _routing_check(report), _critic_check(report),
                   _progress_check(report, supervisor), _error_handling_check(store)]
    finally:
        set_llm(None)
    for spec, llm in (models or {}).items():
        checks.append(model_check(spec, llm))
    counts = {s: sum(1 for c in checks if c.status == s) for s in (WORKING, PARTIAL, NOT_WORKING)}
    return {"checks": [c.as_dict() for c in checks], "counts": counts,
            "failures": [{"section": f.section, "case": f.case, "expected": f.expected, "actual": f.actual,
                          "detail": f.detail} for f in report.failures]}
