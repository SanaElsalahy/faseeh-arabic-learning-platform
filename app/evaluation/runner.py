"""Benchmark runner: offline (deterministic) and live (Gemini / Whisper) evaluations.

    python -m app.evaluation.run --offline            # no network, no API keys
    python -m app.evaluation.run --live               # adds Gemini rubric and Whisper WER checks
    python -m app.evaluation.run --offline --json out.json --markdown out.md

Nothing is fabricated: every metric is computed from the runs below, and live sections report
``skipped`` with the reason when a service is unavailable.
"""

from __future__ import annotations

import json
import statistics
import time
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Optional

from app.agents.intent import parse_intent
from app.config import get_settings
from app.content.models import CEFR_LEVELS
from app.content.store import get_content_store
from app.evaluation.cases import (NORMALIZATION_CASES, ROUTING_CASES, AssessmentCase,
                                  build_assessment_cases, build_leak_cases)
from app.integrations.llm import LLMError, LLMUnavailable, MockLLM, get_llm
from app.schemas.responses import HIDDEN_ACTIVITY_FIELDS, Skill
from app.services.arabic_text import comparison_text, matches_any
from app.speech.metrics import compare_transcripts


@dataclass
class Failure:
    section: str
    case: str
    expected: Any
    actual: Any
    detail: str = ""


@dataclass
class Report:
    generated_at: str
    mode: str
    content: dict[str, Any]
    sections: dict[str, Any] = field(default_factory=dict)
    failures: list[Failure] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {"generated_at": self.generated_at, "mode": self.mode, "content": self.content,
                "sections": self.sections, "failures": [asdict(f) for f in self.failures]}


def _rate(numerator: int, denominator: int) -> Optional[float]:
    return round(numerator / denominator, 4) if denominator else None


# ---------------------------------------------------------------------- offline sections

def eval_normalization(report: Report) -> None:
    passed = 0
    for case in NORMALIZATION_CASES:
        matched = matches_any(case.answer, [case.key]) is not None
        if matched == case.should_match:
            passed += 1
        else:
            report.failures.append(Failure("normalization", f"{case.answer!r} vs {case.key!r}",
                                           case.should_match, matched, case.note))
    report.sections["normalization"] = {"cases": len(NORMALIZATION_CASES), "passed": passed,
                                        "accuracy": _rate(passed, len(NORMALIZATION_CASES))}


def eval_routing(report: Report) -> None:
    skill_ok = level_ok = task_ok = 0
    level_cases = task_cases = 0
    for case in ROUTING_CASES:
        intent = parse_intent(case.message)
        got = intent.skill.value if intent.skill else None
        if got == case.skill:
            skill_ok += 1
        else:
            report.failures.append(Failure("routing", case.message, case.skill, got))
        if case.level:
            level_cases += 1
            level_ok += int((intent.level.value if intent.level else None) == case.level)
        if case.task:
            task_cases += 1
            task_ok += int(intent.task == case.task)
    report.sections["routing"] = {"cases": len(ROUTING_CASES), "skill_accuracy": _rate(skill_ok, len(ROUTING_CASES)),
                                  "level_accuracy": _rate(level_ok, level_cases),
                                  "task_accuracy": _rate(task_ok, task_cases)}


def eval_assessment(report: Report, supervisor: Any, cases: list[AssessmentCase]) -> None:
    """Keyed assessment accuracy, Critic agreement, mastery policy and latency per skill/level."""
    per_skill: dict[str, Counter] = defaultdict(Counter)
    per_level: dict[str, Counter] = defaultdict(Counter)
    latencies: dict[str, list[float]] = defaultdict(list)
    critic = Counter()
    policy_violations = 0
    for index, case in enumerate(cases):
        learner = f"bench-{case.skill}-{case.level}"
        started = time.perf_counter()
        try:
            response = supervisor.submit(learner, case.activity_id, case.answer, submission_id=f"c{index}")
        except Exception as exc:  # noqa: BLE001
            report.failures.append(Failure("assessment", f"{case.activity_id} [{case.kind}]",
                                           case.expected_correct, f"error: {exc}"))
            per_skill[case.skill]["errors"] += 1
            continue
        latencies[case.skill].append((time.perf_counter() - started) * 1000)
        result, decision = response["result"], response["critic"].decision.value
        critic[decision] += 1
        per_skill[case.skill]["cases"] += 1
        per_level[case.level]["cases"] += 1
        if result.correct == case.expected_correct:
            per_skill[case.skill]["verdict_ok"] += 1
            per_level[case.level]["verdict_ok"] += 1
        else:
            report.failures.append(Failure("assessment", f"{case.activity_id} [{case.kind}]",
                                           case.expected_correct, result.correct, result.evidence[:160]))
        if decision == "approved":
            per_skill[case.skill]["critic_approved"] += 1
        # Policy: mastery changes only on approval, and never for an empty answer / no speech.
        expected_update = decision == "approved" and not ({"no_answer", "no_speech"} & set(result.error_tags))
        if response["state_updated"] != expected_update:
            policy_violations += 1
            report.failures.append(Failure("mastery_policy", case.activity_id, decision == "approved",
                                           response["state_updated"]))
    section: dict[str, Any] = {"cases": len(cases), "critic_decisions": dict(critic),
                               "mastery_policy_violations": policy_violations, "per_skill": {}, "per_level": {}}
    for skill, counts in per_skill.items():
        values = latencies.get(skill, [])
        section["per_skill"][skill] = {
            "cases": counts["cases"], "verdict_accuracy": _rate(counts["verdict_ok"], counts["cases"]),
            "critic_approval_rate": _rate(counts["critic_approved"], counts["cases"]),
            "errors": counts["errors"],
            "latency_ms_median": round(statistics.median(values), 1) if values else None,
            "latency_ms_p95": round(sorted(values)[int(0.95 * (len(values) - 1))], 1) if values else None}
    for level in CEFR_LEVELS:
        counts = per_level.get(level)
        if counts:
            section["per_level"][level] = {"cases": counts["cases"],
                                           "verdict_accuracy": _rate(counts["verdict_ok"], counts["cases"])}
    report.sections["assessment"] = section


def eval_leaks(report: Report, supervisor: Any) -> None:
    cases = build_leak_cases(supervisor.agents[Skill.reading].store)
    activities = {c.activity_id: supervisor.find_activity(c.activity_id) for c in cases}
    # Text shared by many activities (prompt templates, instructions, level notes, licences) is
    # boilerplate written before any item existed; a one-word gloss that happens to occur in it
    # ("meaning", "which") is not a leak. Only item-specific text is checked.
    item_fields = ("prompt", "content", "tts_text", "audio_reference")
    frequency = Counter(getattr(a, f) for a in activities.values() for f in item_fields if getattr(a, f))
    leaks = 0
    for case in cases:
        activity = activities[case.activity_id]
        specific = [getattr(activity, f) for f in item_fields
                    if getattr(activity, f) and frequency[getattr(activity, f)] < 5]
        specific.append(json.dumps(activity.details, ensure_ascii=False))
        public_norm = comparison_text(" ".join(specific))
        for secret in case.secrets:
            key = comparison_text(secret)
            # A multiple-choice key legitimately appears among the choices; a read-aloud target is
            # the content itself. Only keys that are not meant to be visible count as leaks.
            if activity.choices or activity.task in ("read_aloud", "repeat_after_audio", "dictation",
                                                     "sentence_construction"):
                continue
            # Extractive comprehension: the answer is a span of the passage by design.
            if key and f" {key} " in f" {comparison_text(activity.content)} ":
                continue
            if key and f" {key} " in f" {public_norm} ":
                leaks += 1
                report.failures.append(Failure("answer_leak", case.activity_id, "hidden", "visible", secret[:60]))
                break
    report.sections["answer_leaks"] = {"activities_checked": len(cases), "leaks": leaks}


def eval_cefr_coverage(report: Report) -> None:
    stats = get_content_store().stats()
    report.sections["cefr_coverage"] = {"coverage": stats["coverage"], "gaps": stats["coverage_gaps"],
                                        "level_basis": stats["level_basis"], "review_status": stats["review_status"]}


def rubric_lines(prompt: str) -> list[str]:
    """The rubric criteria exactly as :func:`evaluate_with_rubric` lists them in its prompt."""
    lines = prompt.splitlines()
    start = next(i for i, l in enumerate(lines) if l.startswith("Rubric criteria"))
    out = []
    for line in lines[start + 1:]:
        if not line.startswith("- "):
            break
        out.append(line[2:])
    return out


def eval_critic_logic(report: Report, supervisor: Any) -> None:
    """Critic must reject contradictions and ungrounded corrections (deterministic cases)."""
    from app.agents.supervisor import Supervisor
    from app.schemas.responses import CriticDecision
    checks = {"rejects_wrong_verdict": False, "rejects_unapproved_feedback": False,
              "rejects_ungrounded_correction": False, "requires_review_low_confidence": False,
              "approves_consistent_result": False}
    sup: Supervisor = supervisor
    activity = next(a for a in sup.agents[Skill.vocabulary].pool("A1") if a.task == "ar_to_en")
    state = sup.get_state("critic-bench")
    good = sup.agents[Skill.vocabulary].assess(activity, activity.expected_answer, None, None, state)
    checks["approves_consistent_result"] = sup.critic.review(good, activity, answer=activity.expected_answer).decision == CriticDecision.approved
    flipped = good.model_copy(update={"correct": False, "feedback": activity.approved_feedback_incorrect})
    checks["rejects_wrong_verdict"] = sup.critic.review(flipped, activity, answer=activity.expected_answer).decision == CriticDecision.rejected
    unapproved = good.model_copy(update={"feedback": "Made-up feedback"})
    checks["rejects_unapproved_feedback"] = sup.critic.review(unapproved, activity, answer=activity.expected_answer).decision == CriticDecision.rejected
    low = good.model_copy(update={"confidence": 0.3})
    checks["requires_review_low_confidence"] = sup.critic.review(low, activity, answer=activity.expected_answer).decision == CriticDecision.requires_review
    rubric_activity = next(a for a in sup.agents[Skill.writing].pool("A2") if a.task == "free_writing")
    mock = MockLLM({"RubricEvaluation": {
        "scores": [{"criterion": c, "score": 0.8} for c in rubric_activity.rubric], "overall": 0.8,
        "task_completed": True, "corrections": [{"original": "كلمة غير موجودة", "corrected": "x"}],
        "feedback": "ok"}})
    from app.agents.writing_agent import WritingAgent
    agent = WritingAgent(store=sup.agents[Skill.writing].store, llm=mock)
    text = ("أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة. "
            "في المساء أقرأ كتابًا أو أزور أصدقائي ثم أنام مبكرًا.")
    result = agent.assess(rubric_activity, text, None, None, state)
    assert result.rubric_scores, "benchmark text must pass the length precheck"
    from app.services.critic import Critic
    decision = Critic(llm=mock, use_second_opinion=False).review(result, rubric_activity, answer=text, revisions_left=1)
    checks["rejects_ungrounded_correction"] = decision.decision == CriticDecision.rejected and decision.revision_requested
    for name, passed in checks.items():
        if not passed:
            report.failures.append(Failure("critic", name, True, False))
    report.sections["critic_logic"] = {"checks": checks, "passed": sum(checks.values()), "total": len(checks)}


def eval_graph_revision(report: Report) -> None:
    """The revision loop must retry a rejected rubric assessment and stop at the bound."""
    from app.agents.supervisor import Supervisor
    store = get_content_store()
    calls = {"n": 0}

    def responder(prompt: str) -> dict[str, Any]:
        calls["n"] += 1
        rubric = rubric_lines(prompt)
        ungrounded = calls["n"] == 1
        return {"scores": [{"criterion": c, "score": 0.7} for c in rubric], "overall": 0.7,
                "task_completed": True, "feedback": "Nice work.",
                "corrections": [{"original": "غير موجود", "corrected": "x"}] if ungrounded else []}
    mock = MockLLM({"RubricEvaluation": responder, "SecondOpinion": {"overall": 0.7, "task_completed": True, "concerns": []}})
    sup = Supervisor(store=store, llm=mock, max_revisions=2)
    activity = next(a for a in sup.agents[Skill.writing].pool("A2") if a.task == "free_writing")
    text = ("أستيقظ في الساعة السابعة ثم أتناول الفطور مع أسرتي وأذهب إلى العمل بالحافلة. "
            "في المساء أقرأ كتابًا أو أزور أصدقائي ثم أنام مبكرًا.")
    response = sup.submit("graph-bench", activity.activity_id, text)
    ok = response["revisions"] == 1 and response["critic"].decision.value == "approved" and calls["n"] == 2
    if not ok:
        report.failures.append(Failure("graph_revision", activity.activity_id, "1 revision then approved",
                                       f"revisions={response['revisions']} decision={response['critic'].decision.value} calls={calls['n']}"))
    report.sections["graph_revision_loop"] = {"revisions": response["revisions"], "llm_calls": calls["n"],
                                              "final_decision": response["critic"].decision.value,
                                              "nodes": [s["node"] for s in response["trace"]], "passed": ok}


# ---------------------------------------------------------------------- live sections

def eval_live_llm(report: Report, supervisor: Any, limit: int = 2) -> None:
    llm = get_llm()
    if not llm.available():
        report.sections["live_llm"] = {"skipped": True, "reason": "no LLM configured"}
        return
    from app.services.rubric import evaluate_with_rubric
    # (prompt id, learner text, expected to pass): on-task answers at the prompt's level, one
    # off-topic answer, one answer in the wrong language.
    samples = {
        "A1-on-task": ("writing:wr_a1_introduce", "اسمي سارة. أنا من كندا. أنا طالبة.", True),
        "B1-on-task": ("writing:wr_b1_advice", "أنصحك بأن تقرأ نصًّا قصيرًا كل يوم وأن تكتب الكلمات الجديدة في "
                       "دفتر. من المهمّ أن تستمع إلى العربية يوميًّا لأنّ الممارسة تجعل التعلّم أسهل.", True),
        "A2-off-topic": ("writing:wr_a2_routine", "القطط حيوانات لطيفة وتحب النوم طوال اليوم والقطط تأكل السمك.", False),
    }
    results = []
    started = time.perf_counter()
    for name, (activity_id, text, should_pass) in list(samples.items())[: limit + 1]:
        activity = supervisor.find_activity(activity_id)
        try:
            ev = evaluate_with_rubric(llm, skill="writing", level=activity.level.value, task_prompt=activity.prompt,
                                      rubric=activity.rubric, learner_text=text)
            results.append({"case": name, "overall": ev.overall, "task_completed": ev.task_completed,
                            "expected_pass": should_pass, "agrees": ev.passed() == should_pass,
                            "corrections": len(ev.corrections), "feedback": ev.feedback[:200],
                            "corrections_grounded": all(comparison_text(c.original) in comparison_text(text)
                                                        for c in ev.corrections)})
            if ev.passed() != should_pass:
                report.failures.append(Failure("live_llm", name, should_pass, ev.passed(), ev.feedback[:120]))
        except (LLMError, LLMUnavailable) as exc:
            results.append({"case": name, "error": str(exc)[:200]})
            report.failures.append(Failure("live_llm", name, "response", f"error: {str(exc)[:120]}"))
    report.sections["live_llm"] = {"model": llm.name, "cases": results, "usage": llm.usage.as_dict(),
                                   "seconds": round(time.perf_counter() - started, 1),
                                   "agreement_rate": _rate(sum(1 for r in results if r.get("agrees")), len(results))}


def eval_live_whisper(report: Report, limit: int = 10) -> None:
    from app.speech.stt import FasterWhisperSTT, STTError
    settings = get_settings()
    stt = FasterWhisperSTT()
    usable, reason = stt.available()
    if not usable:
        report.sections["live_whisper"] = {"skipped": True, "reason": reason}
        return
    if not FasterWhisperSTT.model_is_cached(settings.whisper_model):
        report.sections["live_whisper"] = {"skipped": True,
                                           "reason": f"Whisper model '{settings.whisper_model}' is not downloaded"}
        return
    store = get_content_store()
    clips = [r for r in store.records.get("listening", []) if getattr(r, "audio_kind", "") == "human_recording"][:limit]
    rows, errors = [], 0
    for record in clips:
        path = settings.audio_dir / record.audio
        try:
            tr = stt.transcribe(path.read_bytes(), record.audio)
        except STTError as exc:
            errors += 1
            rows.append({"id": record.id, "error": str(exc)[:120]})
            continue
        reference = record.questions[0].answer
        cmp = compare_transcripts(reference, tr.text)
        rows.append({"id": record.id, "level": record.level, "reference": reference, "hypothesis": tr.text,
                     "wer": round(cmp.wer, 3), "cer": round(cmp.cer, 3),
                     "seconds": round(tr.processing_seconds, 2), "audio_seconds": tr.duration_seconds})
    scored = [r for r in rows if "wer" in r]
    report.sections["live_whisper"] = {
        "model": settings.whisper_model, "device": settings.whisper_device, "clips": len(rows), "errors": errors,
        "mean_wer": round(statistics.mean(r["wer"] for r in scored), 3) if scored else None,
        "mean_cer": round(statistics.mean(r["cer"] for r in scored), 3) if scored else None,
        "real_time_factor": (round(sum(r["seconds"] for r in scored) / sum(r["audio_seconds"] or 0 for r in scored), 2)
                             if scored and sum(r["audio_seconds"] or 0 for r in scored) else None),
        "rows": rows}


# ---------------------------------------------------------------------- orchestration

def run(mode: str = "offline", *, per_level: int = 4) -> Report:
    from app.agents.supervisor import Supervisor
    from app.integrations.llm import set_llm
    store = get_content_store()
    report = Report(generated_at=datetime.now(timezone.utc).isoformat(timespec="seconds"), mode=mode,
                    content={"total_records": store.stats()["total_records"],
                             "per_skill": store.stats()["per_skill"]})
    # Offline sections run with a null LLM so nothing depends on the network.
    from app.integrations.llm import NullLLM
    set_llm(NullLLM("benchmark offline"))
    try:
        supervisor = Supervisor(store=store, max_revisions=2)
        eval_normalization(report)
        eval_routing(report)
        eval_cefr_coverage(report)
        eval_assessment(report, supervisor, build_assessment_cases(store, per_level))
        eval_leaks(report, supervisor)
        eval_critic_logic(report, supervisor)
        eval_graph_revision(report)
    finally:
        set_llm(None)
    if mode == "live":
        eval_live_llm(report, Supervisor(store=store))
        eval_live_whisper(report)
    report.sections["summary"] = {"failures": len(report.failures),
                                  "sections": {k: ("skipped" if isinstance(v, dict) and v.get("skipped") else "ran")
                                               for k, v in report.sections.items()}}
    return report


def to_markdown(report: Report) -> str:
    s = report.sections
    lines = [f"# Faseeh benchmark report ({report.mode})", "", f"Generated: {report.generated_at}", "",
             f"Content: {report.content['total_records']} approved records ({json.dumps(report.content['per_skill'])})", ""]
    if "normalization" in s:
        lines += ["## Normalization", f"- {s['normalization']['passed']}/{s['normalization']['cases']} cases "
                  f"(accuracy {s['normalization']['accuracy']})", ""]
    if "routing" in s:
        r = s["routing"]
        lines += ["## Supervisor routing (deterministic intent parser)",
                  f"- skill accuracy {r['skill_accuracy']} on {r['cases']} requests; level accuracy "
                  f"{r['level_accuracy']}; task accuracy {r['task_accuracy']}", ""]
    if "assessment" in s:
        a = s["assessment"]
        lines += ["## Keyed assessment (all skills, all levels with content)",
                  f"- {a['cases']} cases; Critic decisions {json.dumps(a['critic_decisions'])}; "
                  f"mastery-policy violations {a['mastery_policy_violations']}", "",
                  "| skill | cases | verdict accuracy | critic approval | median ms | p95 ms |", "|---|---|---|---|---|---|"]
        for skill, row in a["per_skill"].items():
            lines.append(f"| {skill} | {row['cases']} | {row['verdict_accuracy']} | {row['critic_approval_rate']} | "
                         f"{row['latency_ms_median']} | {row['latency_ms_p95']} |")
        lines += ["", "| level | cases | verdict accuracy |", "|---|---|---|"]
        for level, row in a["per_level"].items():
            lines.append(f"| {level} | {row['cases']} | {row['verdict_accuracy']} |")
        lines.append("")
    if "answer_leaks" in s:
        lines += ["## Answer-key leakage", f"- {s['answer_leaks']['activities_checked']} activities checked, "
                  f"{s['answer_leaks']['leaks']} leak(s)", ""]
    if "critic_logic" in s:
        lines += ["## Critic logic", f"- {s['critic_logic']['passed']}/{s['critic_logic']['total']} checks: "
                  + ", ".join(f"{k}={'ok' if v else 'FAIL'}" for k, v in s["critic_logic"]["checks"].items()), ""]
    if "graph_revision_loop" in s:
        g = s["graph_revision_loop"]
        lines += ["## LangGraph revision loop", f"- revisions {g['revisions']}, LLM calls {g['llm_calls']}, "
                  f"final decision {g['final_decision']}, passed={g['passed']}",
                  f"- nodes: {' -> '.join(g['nodes'])}", ""]
    if "cefr_coverage" in s:
        c = s["cefr_coverage"]["coverage"]
        lines += ["## CEFR coverage (approved records)", "| skill | " + " | ".join(CEFR_LEVELS) + " |",
                  "|---|" + "---|" * len(CEFR_LEVELS)]
        for skill, row in c.items():
            lines.append(f"| {skill} | " + " | ".join(str(row[l]) for l in CEFR_LEVELS) + " |")
        lines += [f"- gaps: {', '.join(s['cefr_coverage']['gaps']) or 'none'}", ""]
    for key, title in (("live_llm", "Live Gemini rubric evaluation"), ("live_whisper", "Live Whisper (faster-whisper) WER")):
        if key in s:
            v = s[key]
            lines.append(f"## {title}")
            if v.get("skipped"):
                lines += [f"- skipped: {v['reason']}", ""]
            elif key == "live_llm":
                lines += [f"- model {v['model']}; agreement with expected pass/fail {v['agreement_rate']}; "
                          f"usage {json.dumps(v['usage'])}; {v['seconds']}s"]
                for c in v["cases"]:
                    lines.append(f"  - {c}")
                lines.append("")
            else:
                lines += [f"- model {v['model']} ({v['device']}): {v['clips']} clips, mean WER {v['mean_wer']}, "
                          f"mean CER {v['mean_cer']}, real-time factor {v['real_time_factor']}, errors {v['errors']}"]
                for row in v["rows"][:10]:
                    if "wer" in row:
                        lines.append(f"  - [{row['level']}] WER {row['wer']}: ref «{row['reference']}» hyp «{row['hypothesis']}»")
                lines.append("")
    lines += ["## Failures", ""]
    if not report.failures:
        lines.append("None.")
    for f in report.failures:
        lines.append(f"- **{f.section}** {f.case}: expected {f.expected!r}, got {f.actual!r} {f.detail}")
    return "\n".join(lines) + "\n"


def save(report: Report, json_path: Optional[Path] = None, markdown_path: Optional[Path] = None) -> None:
    if json_path:
        json_path.parent.mkdir(parents=True, exist_ok=True)
        json_path.write_text(json.dumps(report.as_dict(), ensure_ascii=False, indent=2, default=str),
                             encoding="utf-8", newline="\n")
    if markdown_path:
        markdown_path.parent.mkdir(parents=True, exist_ok=True)
        markdown_path.write_text(to_markdown(report), encoding="utf-8", newline="\n")
