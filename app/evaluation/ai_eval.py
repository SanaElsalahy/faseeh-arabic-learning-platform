"""AI evaluation suite: Evaluator Agent, agent quality, model comparison, system functionality.

    python -m app.evaluation.ai_eval                          # Gemini vs Claude, judged by both
    python -m app.evaluation.ai_eval --models gemini --judges claude
    python -m app.evaluation.ai_eval --models gemini:gemini-2.5-flash,claude:claude-haiku-5-5
    python -m app.evaluation.ai_eval --list                   # saved runs

What it does, in order:

1. System functionality: every area gets Working / Partially Working / Not Working
   (:mod:`app.evaluation.system_check`).
2. Agent quality: real responses from all nine agents (:func:`collect.collect_agent_items`) are
   scored by the Evaluator Agent (:mod:`app.evaluation.judge`) on nine criteria; per agent we
   report means, ratings, strengths, weaknesses and what to improve.
3. Model comparison: the same model-dependent cases run through the real agents with each model
   plugged in, judged with identical criteria; the winner and the reasons are reported.
4. Everything is saved (JSON, Markdown and two CSV spreadsheets) under ``var/evaluations/`` with a
   copy of the latest run in ``docs/results/ai_evaluation_latest.*`` (``ai_evaluation_latest.csv``:
   one row per judged answer; ``ai_evaluation_latest_summary.csv``: one row per agent and model).

Scores are never made up: a section whose model or judge is unavailable is reported as skipped with
the reason. API keys are read from the environment only and are scrubbed from every saved report.
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import statistics
import sys
import time
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable, Optional

from app.config import PROJECT_ROOT, get_settings
from app.evaluation.collect import collect_agent_items, collect_model_items
from app.evaluation.judge import AGENT_ROLES, CRITERIA, CRITERION_KEYS, EvaluatorAgent, JudgedItem
from app.evaluation.system_check import NOT_WORKING, WORKING, run_system_checks
from app.integrations.llm import LLMService, build_llm

AGENT_ORDER = list(AGENT_ROLES)
LABELS = {key: label for key, label, _ in CRITERIA}
RUNS_DIR = PROJECT_ROOT / "var" / "evaluations"
LATEST_DIR = PROJECT_ROOT / "docs" / "results"


# ---------------------------------------------------------------------- judging

def judge_items(items: list, judges: list[EvaluatorAgent]) -> list[JudgedItem]:
    return [judge.evaluate(item) for item in items for judge in judges]


def _mean(values: Iterable[Optional[float]]) -> Optional[float]:
    values = [v for v in values if v is not None]
    return round(statistics.mean(values), 2) if values else None


def criterion_means(judged: list[JudgedItem]) -> dict[str, Optional[float]]:
    by: dict[str, list[int]] = defaultdict(list)
    for j in judged:
        for s in (j.verdict or {}).get("scores", []):
            if s.get("score") is not None:
                by[s["criterion"]].append(s["score"])
    return {key: _mean(by.get(key, [])) for key in CRITERION_KEYS}


def _objective(items: list) -> dict[str, Any]:
    flags = [v for item in items for v in item.checks.values() if isinstance(v, bool)]
    return {"checks": len(flags), "passed": sum(flags), "rate": round(sum(flags) / len(flags), 3) if flags else None}


def agent_quality(items: list, judged: list[JudgedItem]) -> dict[str, Any]:
    """Per agent: criterion means, ratings, objective checks, strengths, weaknesses, improvements."""
    out: dict[str, Any] = {}
    for agent in AGENT_ORDER:
        mine = [i for i in items if i.agent == agent]
        if not mine:
            continue
        ids = {i.case_id for i in mine}
        verdicts = [j for j in judged if j.item.case_id in ids and j.verdict]
        means = criterion_means(verdicts)
        ratings = Counter(j.verdict["rating"] for j in verdicts)
        scored = {k: v for k, v in means.items() if v is not None and k != "overall"}
        strengths = [f"{LABELS[k]} ({v})" for k, v in sorted(scored.items(), key=lambda kv: -kv[1]) if v >= 4.5][:4]
        weaknesses = [f"{LABELS[k]} ({v})" for k, v in sorted(scored.items(), key=lambda kv: kv[1]) if v <= 3.5][:4]
        improvements: list[str] = []
        for j in verdicts:
            for issue in j.verdict.get("issues", []):
                text = f"[{issue['kind']}] {issue['detail']}"
                if text not in improvements:
                    improvements.append(text)
            for s in j.verdict.get("scores", []):
                if s.get("score") is not None and s["score"] <= 3:
                    text = f"{LABELS[s['criterion']]}: {s['explanation']}"
                    if text not in improvements:
                        improvements.append(text)
        errors = [i.case_id for i in mine if i.error]
        objective = _objective(mine)
        failed_checks = [f"{i.case_id}: {k}" for i in mine for k, v in i.checks.items() if v is False]
        if errors:
            improvements.insert(0, f"Failed to respond on {len(errors)} case(s): {', '.join(errors[:3])}")
        for fc in failed_checks[:3]:
            improvements.insert(0, f"Objective check failed — {fc}")
        out[agent] = {"role": AGENT_ROLES[agent], "cases": len(mine), "judged": len(verdicts),
                      "criterion_means": means, "overall": means.get("overall"), "ratings": dict(ratings),
                      "objective_checks": objective, "errors": errors, "strengths": strengths,
                      "weaknesses": weaknesses, "improvements": improvements[:6],
                      "median_latency_ms": _mean([i.latency_ms for i in mine])}
    return out


# ---------------------------------------------------------------------- model comparison

def _overall(judged: JudgedItem) -> Optional[int]:
    return next((s["score"] for s in (judged.verdict or {}).get("scores", []) if s["criterion"] == "overall"), None)


def _provider(name: str) -> str:
    n = name.lower()
    return "claude" if "claude" in n else "gemini" if "gemini" in n else n


def compare_models(models: dict[str, LLMService], judges: list[EvaluatorAgent]) -> dict[str, Any]:
    """Same cases to every model, through the real agents; identical judging; a reasoned winner."""
    rows: dict[str, Any] = {}
    case_ids: dict[str, list[str]] = {}
    for spec, llm in models.items():
        if not llm.available():
            rows[spec] = {"skipped": True, "reason": getattr(llm, "reason", "not configured")}
            continue
        started = time.perf_counter()
        items = collect_model_items(llm)
        judged = judge_items(items, judges)
        verdicts = [j for j in judged if j.verdict]
        case_ids[spec] = [i.case_id.split(":", 1)[-1] for i in items]
        self_judged = [j.name for j in judges if _provider(j.name) == _provider(llm.name)]
        rows[spec] = {"model": llm.name, "cases": len(items), "judged": len(verdicts),
                      "criterion_means": criterion_means(verdicts),
                      "ratings": dict(Counter(j.verdict["rating"] for j in verdicts)),
                      "objective_agreement": _objective(items),
                      "errors": [f"{i.case_id}: {i.error}" for i in items if i.error],
                      "judge_errors": [f"{j.judge}: {j.error}" for j in judged if j.error][:5],
                      "mean_latency_ms": _mean([i.latency_ms for i in items]),
                      "usage": llm.usage.as_dict(), "seconds": round(time.perf_counter() - started, 1),
                      "self_judged_by": self_judged,
                      "per_judge_overall": {j.name: _mean(_overall(v) for v in verdicts if v.judge == j.name)
                                            for j in judges},
                      "items": [j.as_dict() for j in judged]}
    ran = {k: v for k, v in rows.items() if not v.get("skipped") and v["criterion_means"].get("overall") is not None}
    same_cases = len({tuple(v) for v in case_ids.values()}) <= 1
    result: dict[str, Any] = {"models": rows, "same_cases_for_every_model": same_cases,
                              "judges": [j.name for j in judges], "winner": None, "reasons": []}
    if len(ran) >= 2:
        def key(spec: str) -> tuple:
            v = ran[spec]
            return (v["criterion_means"]["overall"], v["objective_agreement"]["rate"] or 0,
                    -(v["mean_latency_ms"] or 0))
        order = sorted(ran, key=key, reverse=True)
        best, second = order[0], order[1]
        b, s = ran[best], ran[second]
        result["ranking"] = order
        tie = (b["criterion_means"]["overall"] == s["criterion_means"]["overall"]
               and b["objective_agreement"]["rate"] == s["objective_agreement"]["rate"])
        result["winner"] = None if tie else best
        reasons = [f"Overall quality {b['criterion_means']['overall']} vs {s['criterion_means']['overall']} "
                   f"({best} vs {second})."]
        for k in CRITERION_KEYS:
            if k == "overall":
                continue
            bv, sv = b["criterion_means"].get(k), s["criterion_means"].get(k)
            if bv is not None and sv is not None and abs(bv - sv) >= 0.25:
                better = best if bv > sv else second
                reasons.append(f"{LABELS[k]}: {bv} vs {sv} — {better} is better.")
        ba, sa = b["objective_agreement"]["rate"], s["objective_agreement"]["rate"]
        if ba is not None and sa is not None:
            reasons.append(f"Agreement with the known right answers: {ba} vs {sa}.")
        if b["mean_latency_ms"] and s["mean_latency_ms"]:
            reasons.append(f"Mean response time: {b['mean_latency_ms']:.0f} ms vs {s['mean_latency_ms']:.0f} ms.")
        if b["self_judged_by"] or s["self_judged_by"]:
            reasons.append("Note: a judge from the same provider as a candidate may favour it; compare the "
                           "per-judge scores (cross-judging) before drawing conclusions.")
        if tie:
            reasons.insert(0, "Tie: the models scored the same overall and on the objective checks.")
        result["reasons"] = reasons
    elif ran:
        result["reasons"] = ["Only one model could be evaluated; add the other API key to compare."]
    else:
        result["reasons"] = ["No model could be evaluated (missing API keys or no judge)."]
    return result


# ---------------------------------------------------------------------- problems and summary

def detected_problems(system: dict[str, Any], quality: dict[str, Any], comparison: dict[str, Any],
                      judged: list[JudgedItem]) -> list[dict[str, str]]:
    problems: list[dict[str, str]] = []
    for c in system.get("checks", []):
        if c["status"] != WORKING:
            problems.append({"source": "system", "where": c["area"], "severity":
                             "high" if c["status"] == NOT_WORKING else "medium", "detail": c["detail"]})
    for j in judged:
        if j.verdict and j.verdict["rating"] != "good":
            for issue in j.verdict.get("issues", []) or [{"kind": "quality", "detail": j.verdict["summary"]}]:
                problems.append({"source": f"judge:{j.judge}", "where": f"{j.item.agent} / {j.item.case_id}",
                                 "severity": "high" if j.verdict["rating"] == "poor" else "low",
                                 "detail": f"[{issue['kind']}] {issue['detail']}"})
        if j.error:
            problems.append({"source": f"judge:{j.judge}", "where": j.item.case_id, "severity": "low",
                             "detail": f"judge could not evaluate: {j.error}"})
    for agent, row in quality.items():
        for case_id in row["errors"]:
            problems.append({"source": "agent", "where": f"{agent} / {case_id}", "severity": "high",
                             "detail": "agent failed to respond"})
    for spec, row in comparison.get("models", {}).items():
        if row.get("skipped"):
            continue
        for err in row.get("errors", []):
            problems.append({"source": "model", "where": spec, "severity": "medium", "detail": err})
        for judged_item in row.get("items", []):
            verdict = judged_item.get("verdict")
            if verdict and verdict["rating"] == "poor":
                for issue in verdict.get("issues", []) or [{"kind": "quality", "detail": verdict["summary"]}]:
                    problems.append({"source": f"judge:{judged_item['judge']}",
                                     "where": f"model {spec} / {judged_item['item']['case_id']}", "severity": "medium",
                                     "detail": f"[{issue['kind']}] {issue['detail']}"})
    seen, unique = set(), []
    for p in problems:
        key = (p["where"], p["detail"])
        if key not in seen:
            seen.add(key)
            unique.append(p)
    return unique


def overall_summary(system: dict[str, Any], quality: dict[str, Any], comparison: dict[str, Any],
                    judged: list[JudgedItem]) -> dict[str, Any]:
    verdicts = [j for j in judged if j.verdict]
    ratings = Counter(j.verdict["rating"] for j in verdicts)
    ranked = sorted(((a, r["overall"]) for a, r in quality.items() if r["overall"] is not None),
                    key=lambda kv: kv[1])
    objective = [r["objective_checks"] for r in quality.values() if r["objective_checks"]["checks"]]
    passed = sum(o["passed"] for o in objective)
    total = sum(o["checks"] for o in objective)
    return {"system_status": system.get("counts", {}),
            "agent_responses_evaluated": sum(r["cases"] for r in quality.values()),
            "judged_responses": len(verdicts), "mean_overall_score": _mean(r for _, r in ranked),
            "ratings": dict(ratings),
            "share_good": round(ratings.get("good", 0) / len(verdicts), 3) if verdicts else None,
            "objective_checks_passed": f"{passed}/{total}",
            "weakest_agent": ranked[0][0] if ranked else None, "strongest_agent": ranked[-1][0] if ranked else None,
            "model_winner": comparison.get("winner")}


# ---------------------------------------------------------------------- run, save, render

def run(model_specs: list[str], judge_specs: list[str], *, per_agent: int = 3, compare: bool = True,
        agents: bool = True, models: Optional[dict[str, LLMService]] = None,
        judges: Optional[list[EvaluatorAgent]] = None) -> dict[str, Any]:
    started = time.perf_counter()
    models = models if models is not None else {spec: build_llm(spec) for spec in model_specs}
    if judges is None:
        judges = [EvaluatorAgent(build_llm(spec)) for spec in judge_specs]
    usable_judges = [j for j in judges if j.available()]
    skipped_judges = [{"judge": getattr(j.llm, "reason", j.name)} for j in judges if not j.available()]
    report: dict[str, Any] = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "config": {"models": list(models), "judges": [j.name for j in usable_judges],
                   "judges_unavailable": skipped_judges, "per_agent": per_agent,
                   "criteria": [{"key": k, "label": l, "definition": d} for k, l, d in CRITERIA]}}
    report["system_functionality"] = run_system_checks(models)
    judged: list[JudgedItem] = []
    quality: dict[str, Any] = {}
    if agents:
        agent_llm = next((m for m in models.values() if m.available()), None)
        items = collect_agent_items(agent_llm, per_agent=per_agent)
        judged = judge_items(items, usable_judges)
        quality = agent_quality(items, judged)
        report["agent_quality"] = {"agents": quality, "responses_from": agent_llm.name if agent_llm else
                                   "no model (LLM-scored tasks skipped)",
                                   "judge_skipped": None if usable_judges else
                                   "no judge model available: only objective checks were computed",
                                   "items": [j.as_dict() for j in judged] if judged else
                                   [{"item": i.as_dict(), "judge": None} for i in items]}
    comparison: dict[str, Any] = {}
    if compare:
        comparison = (compare_models(models, usable_judges) if usable_judges else
                      {"skipped": True, "reason": "no judge model available", "models": {}})
        report["model_comparison"] = comparison
    report["detected_problems"] = detected_problems(report["system_functionality"], quality, comparison, judged)
    report["overall"] = overall_summary(report["system_functionality"], quality, comparison, judged)
    report["overall"]["seconds"] = round(time.perf_counter() - started, 1)
    return report


def _secrets() -> list[str]:
    values = [(os.getenv(k) or "").strip() for k in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY", "OPENAI_API_KEY",
                                                     "DEVELOPER_KEY")]
    return [v for v in values if len(v) >= 8]


def scrub(text: str) -> str:
    for secret in _secrets():
        text = text.replace(secret, "[redacted]")
    return text


def to_markdown(report: dict[str, Any]) -> str:
    lines = ["# Faseeh AI evaluation report", "", f"Generated: {report['generated_at']}", "",
             f"Models: {', '.join(report['config']['models']) or '—'} · Judges: "
             f"{', '.join(report['config']['judges']) or 'none available'}", ""]
    o = report.get("overall", {})
    lines += ["## Overall", f"- System: {o.get('system_status')}",
              f"- Agent responses evaluated: {o.get('agent_responses_evaluated')} (judged {o.get('judged_responses')})",
              f"- Mean overall score: {o.get('mean_overall_score')} · ratings {o.get('ratings')} · good share "
              f"{o.get('share_good')}", f"- Objective checks passed: {o.get('objective_checks_passed')}",
              f"- Strongest agent: {o.get('strongest_agent')} · weakest: {o.get('weakest_agent')}",
              f"- Model winner: {o.get('model_winner') or '—'}", ""]
    lines += ["## System functionality", "| Area | Status | Detail |", "|---|---|---|"]
    for c in report["system_functionality"]["checks"]:
        lines.append(f"| {c['area']} | {c['status']} | {c['detail']} |")
    lines.append("")
    aq = report.get("agent_quality")
    if aq:
        lines += ["## Agent quality", f"Responses produced with: {aq['responses_from']}", ""]
        if aq.get("judge_skipped"):
            lines += [f"> {aq['judge_skipped']}", ""]
        header = "| Agent | Cases | " + " | ".join(LABELS[k] for k in CRITERION_KEYS) + " | Objective |"
        lines += [header, "|" + "---|" * (len(CRITERION_KEYS) + 3)]
        for agent, r in aq["agents"].items():
            m = r["criterion_means"]
            obj = r["objective_checks"]
            lines.append(f"| {agent} | {r['cases']} | " + " | ".join(str(m.get(k) if m.get(k) is not None else "—")
                                                                      for k in CRITERION_KEYS)
                         + f" | {obj['passed']}/{obj['checks']} |")
        lines.append("")
        for agent, r in aq["agents"].items():
            lines += [f"### {agent}", f"- Strengths: {', '.join(r['strengths']) or '—'}",
                      f"- Weaknesses: {', '.join(r['weaknesses']) or '—'}"]
            for imp in r["improvements"]:
                lines.append(f"  - Improve: {imp}")
            lines.append("")
    mc = report.get("model_comparison")
    if mc:
        lines += ["## Model comparison"]
        if mc.get("skipped"):
            lines += [f"- skipped: {mc['reason']}", ""]
        else:
            lines += [f"Judges: {', '.join(mc['judges'])} · same cases for every model: "
                      f"{mc['same_cases_for_every_model']}", "",
                      "| Model | Cases | " + " | ".join(LABELS[k] for k in CRITERION_KEYS)
                      + " | Agreement | Mean ms |", "|" + "---|" * (len(CRITERION_KEYS) + 4)]
            for spec, r in mc["models"].items():
                if r.get("skipped"):
                    lines.append(f"| {spec} | skipped: {r['reason']} |" + " |" * (len(CRITERION_KEYS) + 2))
                    continue
                m = r["criterion_means"]
                lines.append(f"| {r['model']} | {r['cases']} | " + " | ".join(str(m.get(k) or "—") for k in CRITERION_KEYS)
                             + f" | {r['objective_agreement']['rate']} | {r['mean_latency_ms']} |")
            lines += ["", f"**Winner:** {mc.get('winner') or '—'}"] + [f"- {x}" for x in mc.get("reasons", [])] + [""]
    lines += ["## Detected problems", ""]
    problems = report.get("detected_problems", [])
    if not problems:
        lines.append("None.")
    for p in problems[:60]:
        lines.append(f"- **{p['severity']}** {p['where']} ({p['source']}): {p['detail']}")
    return "\n".join(lines) + "\n"


RESPONSE_COLUMNS = (["section", "response_from", "agent", "case_id", "task", "level", "judge", "rating"]
                    + CRITERION_KEYS + ["objective_checks_passed", "latency_ms", "issues", "judge_summary",
                                        "agent_error", "judge_error"])
SUMMARY_COLUMNS = (["kind", "name", "cases", "judged", "rating_good", "rating_acceptable", "rating_poor"]
                   + CRITERION_KEYS + ["objective_checks_passed", "mean_latency_ms", "note"])


def _checks_text(checks: dict[str, Any]) -> str:
    flags = [v for v in (checks or {}).values() if isinstance(v, bool)]
    return f"{sum(flags)}/{len(flags)}" if flags else ""


def response_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per judged response (agent quality + model comparison); unjudged items get an empty judge."""
    sections = [("agent_quality", (report.get("agent_quality") or {}).get("items", []))]
    for spec, row in (report.get("model_comparison") or {}).get("models", {}).items():
        sections.append((f"model_comparison:{spec}", row.get("items", [])))
    rows = []
    for section, entries in sections:
        for entry in entries:
            item, verdict = entry.get("item") or {}, entry.get("verdict") or {}
            scores = {s["criterion"]: s.get("score") for s in verdict.get("scores", [])}
            rows.append({"section": section, "response_from": item.get("produced_by"), "agent": item.get("agent"),
                         "case_id": item.get("case_id"), "task": item.get("task"), "level": item.get("level"),
                         "judge": entry.get("judge") or "", "rating": verdict.get("rating", ""),
                         **{k: scores.get(k, "") if scores.get(k) is not None else "" for k in CRITERION_KEYS},
                         "objective_checks_passed": _checks_text(item.get("checks") or {}),
                         "latency_ms": item.get("latency_ms"),
                         "issues": " | ".join(f"[{i['kind']}] {i['detail']}" for i in verdict.get("issues", [])),
                         "judge_summary": verdict.get("summary", ""), "agent_error": item.get("error") or "",
                         "judge_error": entry.get("error") or ""})
    return rows


def summary_rows(report: dict[str, Any]) -> list[dict[str, Any]]:
    """One row per agent and one per compared model: criterion means, ratings, objective checks."""
    rows = []
    for agent, r in (report.get("agent_quality") or {}).get("agents", {}).items():
        obj = r["objective_checks"]
        rows.append({"kind": "agent", "name": agent, "cases": r["cases"], "judged": r["judged"],
                     **{f"rating_{k}": r["ratings"].get(k, 0) for k in ("good", "acceptable", "poor")},
                     **{k: "" if r["criterion_means"].get(k) is None else r["criterion_means"][k] for k in CRITERION_KEYS},
                     "objective_checks_passed": f"{obj['passed']}/{obj['checks']}" if obj["checks"] else "",
                     "mean_latency_ms": r.get("median_latency_ms"), "note": "; ".join(r["weaknesses"])})
    mc = report.get("model_comparison") or {}
    for spec, r in mc.get("models", {}).items():
        if r.get("skipped"):
            rows.append({"kind": "model", "name": spec, "note": f"skipped: {r['reason']}"})
            continue
        obj = r["objective_agreement"]
        rows.append({"kind": "model", "name": r["model"], "cases": r["cases"], "judged": r["judged"],
                     **{f"rating_{k}": r["ratings"].get(k, 0) for k in ("good", "acceptable", "poor")},
                     **{k: "" if r["criterion_means"].get(k) is None else r["criterion_means"][k] for k in CRITERION_KEYS},
                     "objective_checks_passed": f"{obj['passed']}/{obj['checks']}" if obj["checks"] else "",
                     "mean_latency_ms": r.get("mean_latency_ms"),
                     "note": "WINNER" if mc.get("winner") == spec else ""})
    return rows


def _write_csv(path: Path, columns: list[str], rows: list[dict[str, Any]]) -> None:
    # utf-8-sig so Excel shows the Arabic text correctly; keys are scrubbed from every cell.
    with path.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({c: scrub("" if row.get(c) is None else str(row.get(c))) for c in columns})


def save(report: dict[str, Any], runs_dir: Path = RUNS_DIR, latest_dir: Optional[Path] = LATEST_DIR) -> dict[str, Path]:
    """Write the run (timestamped) and refresh the latest copy. Keys are scrubbed from every file.

    Files: JSON (everything), Markdown (readable report), ``.csv`` (one row per judged response) and
    ``_summary.csv`` (one row per agent and per compared model).
    """
    stamp = report["generated_at"].replace(":", "").replace("-", "").replace("+0000", "Z")
    body = scrub(json.dumps(report, ensure_ascii=False, indent=2, default=str))
    md = scrub(to_markdown(report))
    responses, summary = response_rows(report), summary_rows(report)
    runs_dir.mkdir(parents=True, exist_ok=True)
    paths = {"json": runs_dir / f"ai_evaluation_{stamp}.json", "markdown": runs_dir / f"ai_evaluation_{stamp}.md",
             "csv": runs_dir / f"ai_evaluation_{stamp}.csv", "summary_csv": runs_dir / f"ai_evaluation_{stamp}_summary.csv"}
    paths["json"].write_text(body, encoding="utf-8", newline="\n")
    paths["markdown"].write_text(md, encoding="utf-8", newline="\n")
    _write_csv(paths["csv"], RESPONSE_COLUMNS, responses)
    _write_csv(paths["summary_csv"], SUMMARY_COLUMNS, summary)
    if latest_dir is not None:
        latest_dir.mkdir(parents=True, exist_ok=True)
        paths["latest_json"] = latest_dir / "ai_evaluation_latest.json"
        paths["latest_markdown"] = latest_dir / "ai_evaluation_latest.md"
        paths["latest_csv"] = latest_dir / "ai_evaluation_latest.csv"
        paths["latest_summary_csv"] = latest_dir / "ai_evaluation_latest_summary.csv"
        paths["latest_json"].write_text(body, encoding="utf-8", newline="\n")
        paths["latest_markdown"].write_text(md, encoding="utf-8", newline="\n")
        _write_csv(paths["latest_csv"], RESPONSE_COLUMNS, responses)
        _write_csv(paths["latest_summary_csv"], SUMMARY_COLUMNS, summary)
    return paths


def list_runs(runs_dir: Path = RUNS_DIR) -> list[dict[str, Any]]:
    runs = []
    for path in sorted(runs_dir.glob("ai_evaluation_*.json"), reverse=True):
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        runs.append({"file": str(path), "generated_at": data.get("generated_at"),
                     "models": data.get("config", {}).get("models"), "judges": data.get("config", {}).get("judges"),
                     "overall": data.get("overall", {})})
    return runs


def patient_gemini(request_timeout: float = 90.0, budget: float = 240.0) -> None:
    """Longer Gemini limits for this offline run only.

    The app keeps Gemini short (10 s per request, 45 s budget, then a 120 s pause) so learners never
    wait; a judge writing nine scored criteria needs longer, and busy-pausing would skip whole
    batches. Only the evaluation process changes; the running app is unaffected.
    """
    from app.integrations import gemini_client
    gemini_client.TIME_BUDGET_SECONDS = budget
    gemini_client.BUSY_SECONDS = 0.0
    gemini_client.reset_gemini_client()
    try:
        gemini_client.get_gemini_client(timeout_seconds=request_timeout)
    except gemini_client.GeminiUnavailableError:
        pass  # no key: the Gemini sections are reported as skipped


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Faseeh AI evaluation: judge, agent quality, model comparison.")
    parser.add_argument("--models", default="gemini,claude", help="comma-separated: gemini[:model], claude[:model]")
    parser.add_argument("--judges", default="claude,gemini", help="judge models (unavailable ones are skipped)")
    parser.add_argument("--per-agent", type=int, default=3, help="keyed cases per skill agent")
    parser.add_argument("--no-compare", action="store_true", help="skip the model comparison")
    parser.add_argument("--no-agents", action="store_true", help="skip the agent quality evaluation")
    parser.add_argument("--list", action="store_true", help="list saved runs and exit")
    parser.add_argument("--quiet", action="store_true")
    args = parser.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    if args.list:
        for r in list_runs():
            print(f"{r['generated_at']}  models={r['models']}  judges={r['judges']}  "
                  f"score={r['overall'].get('mean_overall_score')}  winner={r['overall'].get('model_winner')}  {r['file']}")
        return 0
    specs = [s.strip() for s in args.models.split(",") if s.strip()]
    judge_specs = [s.strip() for s in args.judges.split(",") if s.strip()]
    get_settings()  # loads .env
    patient_gemini()
    for key in ("GEMINI_API_KEY", "ANTHROPIC_API_KEY"):
        print(f"{key}: {'found' if (os.getenv(key) or '').strip() else 'MISSING (that model is skipped)'}")
    print("Running the evaluation; this makes real API calls and usually takes 5-15 minutes...", flush=True)
    report = run(specs, judge_specs, per_agent=args.per_agent, compare=not args.no_compare, agents=not args.no_agents)
    paths = save(report)
    if not args.quiet:
        print(scrub(to_markdown(report)))
    print("Saved:", ", ".join(str(p) for p in paths.values()))
    if "latest_csv" in paths:
        print(f"\nSpreadsheet (one row per judged answer): {paths['latest_csv']}")
        print(f"Summary spreadsheet (one row per agent / model): {paths['latest_summary_csv']}")
    # Exit 1 when a functional area is broken; a model without an API key is reported, not fatal.
    broken = [c for c in report["system_functionality"]["checks"]
              if c["status"] == NOT_WORKING and not c["area"].startswith("model:")]
    return 1 if broken else 0


if __name__ == "__main__":
    raise SystemExit(main())
