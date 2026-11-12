"""Faseeh development & testing dashboard (Streamlit).

    streamlit run app/demo/streamlit_app.py

Talks to the Supervisor directly (same SQLite learner database as the API), so every agent,
the Critic, the placement test and the benchmark can be exercised without writing code. It is a
developer tool, separate from the learner-facing React frontend.
"""

from __future__ import annotations

import html
import json
import sys
from pathlib import Path
from typing import Any, Optional

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.agents.graph import graph_definition  # noqa: E402
from app.agents.supervisor import Supervisor  # noqa: E402
from app.config import PROJECT_ROOT, get_settings, public_status  # noqa: E402
from app.content.models import CEFR_LEVELS  # noqa: E402
from app.content.store import get_content_store  # noqa: E402
from app.database.repository import SqliteLearnerRepository  # noqa: E402
from app.integrations.llm import get_llm  # noqa: E402
from app.schemas.responses import HIDDEN_ACTIVITY_FIELDS, ActivityType, ProficiencyLevel, Skill  # noqa: E402
from app.services import arabic_nlp  # noqa: E402
from app.speech.stt import STTError, stt_status  # noqa: E402
from app.speech.tts import TTSError, get_tts, tts_status  # noqa: E402

PAGES = ["System overview", "Placement test", "Reading", "Writing", "Listening", "Speaking",
         "Vocabulary", "Grammar", "Multi-agent request", "Learner progress", "Benchmark & evaluation"]
SKILL_PAGES = {"Reading": Skill.reading, "Writing": Skill.writing, "Listening": Skill.listening,
               "Speaking": Skill.speaking, "Vocabulary": Skill.vocabulary, "Grammar": Skill.grammar}
CSS = """
<style>
.ar { direction: rtl; text-align: right; font-family: "Noto Naskh Arabic", "Amiri", "Segoe UI", Tahoma, serif;
      font-size: 1.35rem; line-height: 2; background: #f7f3ea; border-radius: 10px; padding: .6rem 1rem; }
.badge { display:inline-block; padding:.1rem .5rem; border-radius:999px; font-size:.8rem; margin-right:.3rem; }
.ok { background:#dcefdc; color:#1d5a1d; } .warn { background:#fff1cc; color:#6b4e00; } .bad { background:#fbd9d9; color:#7a1c1c; }
.draft { background:#eee; color:#444; }
</style>
"""


# ---------------------------------------------------------------------- services

@st.cache_resource(show_spinner=False)
def supervisor() -> Supervisor:
    settings = get_settings()
    try:
        repository = SqliteLearnerRepository(settings.database_path)
    except Exception:  # noqa: BLE001
        repository = None
    return Supervisor(repository=repository)


def badge(text: str, kind: str = "ok") -> str:
    return f'<span class="badge {kind}">{html.escape(str(text))}</span>'


def arabic(text: str) -> None:
    if text:
        st.markdown(f'<div class="ar">{html.escape(text)}</div>', unsafe_allow_html=True)


def tts_button(text: str, key: str, rate: float = 0.9) -> None:
    """Browser speech synthesis (TEXT_TO_SPEECH_PROVIDER=browser); falls back to a notice."""
    try:
        request = get_tts().synthesize(text, rate=rate).as_dict()
    except TTSError as exc:
        st.caption(f"TTS unavailable: {exc}")
        return
    payload = json.dumps(request, ensure_ascii=False)
    st.components.v1.html(f"""
<button id="b{key}" style="padding:.4rem .9rem;border-radius:8px;border:1px solid #999;cursor:pointer">▶ Play (browser TTS)</button>
<button id="s{key}" style="padding:.4rem .9rem;border-radius:8px;border:1px solid #999;cursor:pointer">■ Stop</button>
<span id="n{key}" style="margin-left:.5rem;font:13px sans-serif;color:#555"></span>
<script>
const req = {payload};
const note = document.getElementById("n{key}");
function voice() {{
  const voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
  for (const hint of req.voice_hints) {{ const v = voices.find(v => v.lang && v.lang.toLowerCase().startsWith(hint.toLowerCase())); if (v) return v; }}
  return null;
}}
document.getElementById("b{key}").onclick = () => {{
  if (!window.speechSynthesis) {{ note.textContent = "Speech synthesis is not supported in this browser."; return; }}
  const v = voice();
  if (!v) {{ note.textContent = req.fallback_notice; }}
  const u = new SpeechSynthesisUtterance(req.text); u.lang = req.language; u.rate = req.rate; if (v) u.voice = v;
  window.speechSynthesis.cancel(); window.speechSynthesis.speak(u);
}};
document.getElementById("s{key}").onclick = () => window.speechSynthesis && window.speechSynthesis.cancel();
</script>""", height=50)


def show_activity(activity: dict[str, Any]) -> None:
    tags = [badge(activity["skill"]), badge(activity["level"]), badge(activity.get("task") or activity["activity_type"], "draft")]
    if activity.get("review_status") == "team_draft":
        tags.append(badge("team draft - not teacher-reviewed", "warn"))
    if activity.get("source"):
        tags.append(badge(f"source: {activity['source']}", "draft"))
    st.markdown(" ".join(tags), unsafe_allow_html=True)
    st.markdown(f"**{activity['prompt']}**")
    st.caption(activity["instructions"])
    if activity.get("content"):
        arabic(activity["content"])
    if activity.get("audio_reference"):
        path = get_settings().audio_dir / activity["audio_reference"].removeprefix("/audio/")
        if path.is_file():
            st.audio(str(path))
        else:
            st.warning(f"Audio file missing: {activity['audio_reference']}")
    if activity.get("tts_text"):
        st.caption("This item is voiced by browser text-to-speech (approved BAREC text).")
        tts_button(activity["tts_text"], key=activity["activity_id"].replace(":", "_").replace("#", "_"))
    if activity.get("rubric"):
        with st.expander("Rubric"):
            for item in activity["rubric"]:
                st.write(f"- {item}")
    details = activity.get("details") or {}
    if details.get("scenario"):
        st.info(f"Scenario: {details['scenario']}")
    if details.get("expected_elements"):
        st.caption("Expected elements: " + "; ".join(details["expected_elements"]))
    if activity.get("level_note"):
        st.caption(f"Level basis: {activity.get('level_basis')} - {activity['level_note']}")


def show_result(response: dict[str, Any]) -> None:
    result, critic = response["result"], response["critic"]
    kind = {"approved": "ok", "requires_review": "warn", "rejected": "bad"}[critic.decision.value]
    st.markdown(badge(f"Critic: {critic.decision.value}", kind)
                + badge(f"correct: {result.correct}", "ok" if result.correct else "warn")
                + (badge(f"score {result.score}", "draft") if result.score is not None else "")
                + badge(f"mastery updated: {response['state_updated']}", "ok" if response["state_updated"] else "warn")
                + (badge(f"{response['revisions']} revision(s)", "draft") if response.get("revisions") else ""),
                unsafe_allow_html=True)
    st.write(response["presented_feedback"])
    if result.rubric_scores:
        st.table({k: [v] for k, v in result.rubric_scores.items()})
    reveal = response.get("reveal") or {}
    if reveal:
        with st.expander("Revealed after answering (reference answer, translation, corrections)", expanded=True):
            for key, value in reveal.items():
                if value in (None, [], {}, ""):
                    continue
                if isinstance(value, str) and any("؀" <= ch <= "ۿ" for ch in value):
                    st.markdown(f"**{key}**")
                    arabic(value)
                else:
                    st.write(f"**{key}**:", value)
    with st.expander("Agent evidence, Critic checks and graph trace"):
        st.write("Evidence:", result.evidence)
        st.write("Measured:", result.measured, " Not measured:", result.not_measured)
        if result.metrics:
            st.json(result.metrics)
        st.write("Critic checks:", [f"{c.name}: {'ok' if c.passed else 'FAIL ' + c.detail}" for c in critic.checks])
        st.write("Reviewed by:", critic.reviewed_by)
        st.table([{"node": s["node"], "ms": s["ms"], **{k: str(v) for k, v in s.items() if k not in ("node", "ms")}}
                  for s in response["trace"]])
    if response.get("recommendations"):
        st.caption("Next: " + " | ".join(r["reason"] for r in response["recommendations"][:3]))


# ---------------------------------------------------------------------- pages

def page_overview() -> None:
    st.header("System overview")
    sup = supervisor()
    store = get_content_store()
    stats = store.stats()
    col1, col2, col3 = st.columns(3)
    col1.metric("Approved content records", stats["total_records"])
    col2.metric("Agents", len(sup.agents))
    llm = get_llm()
    col3.metric("LLM", llm.name if llm.available() else "not configured")
    st.subheader("Configuration (secrets shown as present/missing only)")
    st.json(public_status())
    st.subheader("Agents and graph")
    st.write({s.value: type(a).__name__ for s, a in sup.agents.items()})
    st.json(graph_definition())
    st.subheader("Content coverage (approved records per skill and CEFR level)")
    st.table({skill: {lvl: stats["coverage"][skill][lvl] for lvl in CEFR_LEVELS} for skill in stats["coverage"]})
    if stats["coverage_gaps"]:
        st.warning("Coverage gaps: " + ", ".join(stats["coverage_gaps"]))
    st.write("Sources:", stats["source_totals"], "Review status:", stats["review_status"])
    if stats["load_issues"]:
        st.error("Content load issues: " + "; ".join(stats["load_issues"][:5]))
    st.subheader("Speech and NLP")
    st.write({"speech_to_text": stt_status(), "text_to_speech": tts_status(), "arabic_nlp": arabic_nlp.status()})
    st.subheader("Learner database")
    repo = sup.memory.repository
    st.write(repo.summary() if repo is not None else {"backend": "memory (no database)"})
    st.subheader("Tests")
    st.code("python -m pytest -q\npython -m app.evaluation.run --offline", language="bash")
    reports = sorted((PROJECT_ROOT / "docs" / "reports").glob("*.md")) if (PROJECT_ROOT / "docs" / "reports").is_dir() else []
    st.write("Saved reports:", [p.name for p in reports] or "none yet (run the benchmark page)")


def page_skill(name: str, learner_id: str) -> None:
    skill = SKILL_PAGES[name]
    sup = supervisor()
    agent = sup.agents[skill]
    st.header(f"{name} agent")
    state = sup.get_state(learner_id)
    default_level = sup.progress.skill_level(state, skill).value
    c1, c2, c3 = st.columns(3)
    level = c1.selectbox("CEFR level", CEFR_LEVELS, index=CEFR_LEVELS.index(default_level), key=f"{name}-level")
    tasks = ["(any)"] + get_content_store().tasks(skill.value, level)
    if skill == Skill.vocabulary:
        tasks = ["(any)", "recognise", "ar_to_en", "en_to_ar"]
    task = c2.selectbox("Task", tasks, key=f"{name}-task")
    use_llm = c3.checkbox("Use Gemini for lessons", value=False, key=f"{name}-llm")
    key = f"{name}-activity"
    if st.button("Get activity", key=f"{name}-get"):
        try:
            output = sup.run_select(learner_id, skill=skill, level=ProficiencyLevel(level),
                                    task=None if task == "(any)" else task)
            st.session_state[key] = output["activity"].activity_id
            st.session_state.pop(f"{name}-result", None)
        except LookupError as exc:
            st.error(str(exc))
    if skill == Skill.vocabulary:
        query = st.text_input("Search vocabulary (Arabic or English)", key="vocab-search")
        if query:
            st.table(agent.search(query, limit=15))
        if st.checkbox("Show my vocabulary mastery", key="vocab-mastery"):
            st.json(agent.mastery_report(state))
    if skill == Skill.grammar and st.checkbox("Show grammar topics", key="grammar-topics"):
        st.table(agent.topics())
    activity_id = st.session_state.get(key)
    if not activity_id:
        return
    activity = sup.find_activity(activity_id)
    if activity is None:
        st.warning("Activity no longer available; request a new one.")
        return
    public = activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS)
    show_activity(public)
    if st.button("Show lesson / study material", key=f"{name}-lesson"):
        with st.spinner("Preparing lesson..."):
            lesson = sup.lesson(activity_id, use_llm=use_llm)
        if lesson is None:
            st.info("No lesson material for this item.")
        else:
            if lesson.get("reveals_answer"):
                st.warning("Study card: this reveals the answer of the current practice item.")
            st.json(lesson)
    if skill == Skill.reading and activity.task in ("comprehension", "read_sentence", "read_passage"):
        if st.checkbox("Vocabulary assistance (glossary of words in the text)", key=f"{name}-gloss"):
            st.table(sup.agents[Skill.vocabulary].glossary(
                activity.content, exclude=[activity.expected_answer, *activity.accepted_answers]))
    st.subheader("Your answer")
    answer: Optional[str] = None
    transcript: Optional[str] = None
    audio_bytes: Optional[bytes] = None
    if activity.choices:
        answer = st.radio("Choose", activity.choices, key=f"{name}-choice")
    elif skill == Skill.speaking:
        recorded = st.audio_input("Record your answer (microphone)", key=f"{name}-rec")
        if recorded is not None:
            audio_bytes = recorded.getvalue()
        transcript = st.text_input("...or type what you said (transcript)", key=f"{name}-transcript") or None
    else:
        answer = st.text_area("Type your answer (Arabic or English as the task requires)", key=f"{name}-answer",
                              height=120 if activity.task in ("free_writing",) else 70) or None
    if st.button("Submit", key=f"{name}-submit", type="primary"):
        with st.spinner("Supervisor -> agent -> Critic -> progress..."):
            try:
                response = sup.submit(learner_id, activity_id, answer, transcript=transcript,
                                      audio_bytes=audio_bytes,
                                      audio_filename="recording.wav" if audio_bytes else None)
                st.session_state[f"{name}-result"] = response
            except STTError as exc:
                st.error(str(exc))
            except KeyError as exc:
                st.error(f"Unknown activity: {exc}")
    if st.session_state.get(f"{name}-result"):
        response = st.session_state[f"{name}-result"]
        if response.get("transcript"):
            st.markdown("**Recognised speech**")
            arabic(response["transcript"])
            st.json(response.get("asr") or {})
        show_result(response)


def page_placement(learner_id: str) -> None:
    st.header("Placement test (adaptive, four skills)")
    st.caption("Estimated proficiency from a short adaptive test, not a certified CEFR assessment. "
               "Writing and speaking scenarios need the LLM; without it they are held for review.")
    sup = supervisor()
    key = "placement-session"
    c1, c2 = st.columns(2)
    if c1.button("Start a new placement test", type="primary"):
        st.session_state[key] = sup.placement.start(learner_id)
    if c2.button("Finish early (partial report)") and st.session_state.get(key):
        st.session_state[key] = sup.placement.finish(st.session_state[key]["session_id"])
    view = st.session_state.get(key)
    latest = sup.placement.latest_report(learner_id)
    if view is None and latest is not None:
        st.info(f"Latest saved placement: overall {latest.overall_level}, skills {latest.skill_levels}")
        return
    if view is None:
        return
    progress = view["progress"]
    st.progress(min(1.0, progress["answered"] / max(1, progress["planned"])),
                text=f"{progress['answered']} / {progress['planned']} items - current skill: {view['current_skill']}")
    st.write({s: f"{p['answered']}/{p['planned']} (now at {p['current_level']})" for s, p in progress["by_skill"].items()})
    if view.get("last"):
        last = view["last"]
        st.caption(f"Last item: {last['skill']} {last['level']} - "
                   + ("held for review" if last["held_for_review"] else ("correct" if last["correct"] else "incorrect")))
    if view["status"] == "in_progress" and view["activity"]:
        activity = view["activity"]
        show_activity(activity)
        answer = transcript = None
        audio_bytes = None
        if activity["choices"]:
            answer = st.radio("Choose", activity["choices"], key=f"pl-{activity['activity_id']}")
        elif activity["skill"] == "speaking":
            recorded = st.audio_input("Record", key=f"plrec-{activity['activity_id']}")
            if recorded is not None:
                audio_bytes = recorded.getvalue()
            transcript = st.text_input("...or type what you said", key=f"pltr-{activity['activity_id']}") or None
        else:
            answer = st.text_area("Your answer", key=f"plans-{activity['activity_id']}") or None
        b1, b2 = st.columns(2)
        if b1.button("Submit answer", type="primary"):
            try:
                st.session_state[key] = sup.placement.answer(view["session_id"], activity["activity_id"], answer,
                                                             transcript, audio_bytes=audio_bytes,
                                                             audio_filename="recording.wav" if audio_bytes else None)
                st.rerun()
            except (ValueError, STTError) as exc:
                st.error(str(exc))
        if b2.button("Skip (counts as incorrect)"):
            st.session_state[key] = sup.placement.answer(view["session_id"], activity["activity_id"], skip=True)
            st.rerun()
    if view.get("report"):
        report = view["report"]
        st.subheader(f"Result: overall {report['overall_level'] or 'not estimated'} ({report['status']})")
        st.table({s: {"level": e["level"] or "-", "confidence": e["confidence"], "items": e["items"],
                      "correct": e["correct"], "held": e["held_for_review"]} for s, e in report["estimates"].items()})
        st.write("Strengths:", report["strengths"] or "-", " Areas to improve:", report["weaknesses"] or "-")
        st.write(report["explanation"])
        st.caption(report["disclaimer"])
        if report.get("recommendations"):
            st.write("Recommended next activities:")
            for item in report["recommendations"]:
                st.write(f"- **{item['skill']}**: {item['reason']}")


def page_multi_agent(learner_id: str) -> None:
    st.header("Multi-agent request")
    st.caption("One free-text request -> Supervisor intent parsing -> agent routing -> activity. "
               "Submit the answer to watch the Critic and the progress update.")
    sup = supervisor()
    message = st.text_input("Learner request", "I want to practise B1 grammar", key="ma-msg")
    if st.button("Send to Supervisor", type="primary"):
        try:
            output = sup.handle_request(learner_id, message)
            st.session_state["ma-out"] = output
            st.session_state.pop("ma-result", None)
        except LookupError as exc:
            st.error(str(exc))
    output = st.session_state.get("ma-out")
    if not output:
        return
    st.write("Intent:", output["intent"])
    st.info(output["message"])
    if output.get("trace"):
        st.table([{k: str(v) for k, v in s.items()} for s in output["trace"]])
    activity = output.get("activity")
    if activity is None:
        return
    public = activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS)
    show_activity(public)
    answer = (st.radio("Choose", activity.choices, key="ma-choice") if activity.choices
              else st.text_area("Answer / transcript", key="ma-answer") or None)
    if st.button("Submit answer", key="ma-submit"):
        response = sup.submit(learner_id, activity.activity_id, answer,
                              transcript=answer if activity.skill == Skill.speaking else None)
        st.session_state["ma-result"] = response
    if st.session_state.get("ma-result"):
        show_result(st.session_state["ma-result"])


def page_progress(learner_id: str) -> None:
    st.header("Learner progress")
    sup = supervisor()
    summary = sup.summary(learner_id)
    state = sup.get_state(learner_id)
    c1, c2, c3 = st.columns(3)
    c1.metric("Overall level (estimate)", summary["level"], help=f"source: {summary['level_source']}")
    c2.metric("Approved attempts", sum(summary["approved_attempts_by_skill"].values()))
    c3.metric("Pending review", summary["pending_review"])
    st.subheader("Mastery and per-skill level")
    st.table({s: {"mastery": round(m, 3), "level": summary["skill_levels"][s],
                  "attempts": summary["approved_attempts_by_skill"][s],
                  "accuracy": summary["accuracy_by_skill"][s]} for s, m in summary["mastery"].items()})
    if state.placement:
        st.subheader("Placement result")
        st.write({"overall": state.placement.get("overall_level"), "skills": state.placement.get("skill_levels")})
    st.subheader("Recent attempts")
    history = state.history[-20:]
    if history:
        st.table([{k: str(v)[:60] for k, v in h.items()} for h in reversed(history)])
    else:
        st.info("No attempts yet for this learner. Real data only - nothing here is simulated.")
    st.subheader("Vocabulary")
    st.json(sup.agents[Skill.vocabulary].mastery_report(state))
    st.subheader("Grammar")
    st.write(state.grammar or "no grammar attempts yet")
    st.subheader("Weaknesses and due reviews")
    st.write({"recurring": summary["recurring_weaknesses"], "grammar": summary["grammar_weaknesses"],
              "due_reviews": summary["due_reviews"]})
    st.subheader("Recommendations")
    for item in sup.recommendations(learner_id):
        st.write(f"- **{item['skill']}** ({item['priority']}): {item['reason']}")
    repo = sup.memory.repository
    if repo is not None:
        with st.expander("Database rows for this learner"):
            st.write("attempts:", repo.attempts(learner_id, limit=10))
            st.write("placements:", [p["overall_level"] for p in repo.placements(learner_id)])


def page_benchmark() -> None:
    st.header("Benchmark & evaluation")
    st.caption("Offline: deterministic cases (no network). Live: adds Gemini rubric and Whisper WER checks "
               "(needs the API key / model download). Nothing is fabricated: results come from the run.")
    from app.evaluation.runner import run, save, to_markdown
    mode = st.radio("Mode", ["offline", "live"], horizontal=True)
    per_level = st.slider("Keyed activities per skill and level", 1, 8, 2)
    if st.button("Run evaluation suite", type="primary"):
        with st.spinner(f"Running the {mode} suite..."):
            report = run(mode, per_level=per_level)
            out_dir = PROJECT_ROOT / "docs" / "reports"
            save(report, out_dir / f"benchmark_{mode}.json", out_dir / f"benchmark_{mode}.md")
            st.session_state["bench"] = to_markdown(report)
            st.session_state["bench-json"] = json.dumps(report.as_dict(), ensure_ascii=False, indent=2, default=str)
    if st.session_state.get("bench"):
        st.markdown(st.session_state["bench"])
        st.download_button("Export JSON report", st.session_state["bench-json"], "faseeh_benchmark.json")
        st.download_button("Export Markdown report", st.session_state["bench"], "faseeh_benchmark.md")
    else:
        for path in sorted((PROJECT_ROOT / "docs" / "reports").glob("benchmark_*.md")):
            with st.expander(f"Saved report: {path.name}"):
                st.markdown(path.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------- main

def main() -> None:
    st.set_page_config(page_title="Faseeh dev dashboard", page_icon="📚", layout="wide")
    st.markdown(CSS, unsafe_allow_html=True)
    st.sidebar.title("فصيح Faseeh")
    st.sidebar.caption("Development & testing dashboard")
    learner_id = st.sidebar.text_input("Learner id", value="demo_student")
    page = st.sidebar.radio("Page", PAGES)
    st.sidebar.markdown("---")
    llm = get_llm()
    st.sidebar.write("LLM:", llm.name if llm.available() else "not configured (offline mode)")
    st.sidebar.write("STT:", stt_status()["detail"])
    if page == "System overview":
        page_overview()
    elif page == "Placement test":
        page_placement(learner_id)
    elif page in SKILL_PAGES:
        page_skill(page, learner_id)
    elif page == "Multi-agent request":
        page_multi_agent(learner_id)
    elif page == "Learner progress":
        page_progress(learner_id)
    else:
        page_benchmark()


if __name__ == "__main__" or True:  # Streamlit executes the script top to bottom
    main()
