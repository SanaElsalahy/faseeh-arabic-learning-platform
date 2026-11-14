import json

import streamlit as st

from app.config import PROJECT_ROOT
from app.demo.ui import page_header

page_header("Benchmark & evaluation", eyebrow="Developer",
            subtitle="Offline checks run without network access. Live checks call Gemini and run Whisper "
                     "on real recordings. Every number comes from this run.")

with st.container(border=True, horizontal=True, vertical_alignment="bottom"):
    mode = st.segmented_control("Suite", ["offline", "live"], default="offline", key="bench_mode",
                                format_func=str.capitalize)
    per_level = st.number_input("Items per skill and level", min_value=1, max_value=8, value=2,
                                key="bench_per_level", width=200)
    run = st.button("Run evaluation", icon=":material/play_arrow:", type="primary", key="bench_run")
if mode == "live":
    st.caption(":material/info: The live suite makes a few Gemini calls (uses your API quota) and takes "
               "about a minute; Whisper needs its model downloaded.")

if run:
    from app.evaluation.runner import run as run_suite, save, to_markdown
    with st.status(f"Running the {mode} suite...", expanded=False) as status:
        report = run_suite(mode or "offline", per_level=int(per_level))
        out = PROJECT_ROOT / "docs" / "reports"
        save(report, out / f"benchmark_{report.mode}.json", out / f"benchmark_{report.mode}.md")
        status.update(label=f"{report.mode.capitalize()} suite finished · {len(report.failures)} failure(s)",
                      state="complete" if not report.failures else "error")
    st.session_state.bench_markdown = to_markdown(report)
    st.session_state.bench_json = json.dumps(report.as_dict(), ensure_ascii=False, indent=2, default=str)
    st.session_state.bench_sections = report.sections

sections = st.session_state.get("bench_sections")
if sections:
    cols = st.columns(4)
    if "assessment" in sections:
        accuracies = [r["verdict_accuracy"] for r in sections["assessment"]["per_skill"].values()
                      if r["verdict_accuracy"] is not None]
        cols[0].metric("Grading accuracy", f"{min(accuracies):.0%}" if accuracies else "–", border=True,
                       help="Lowest per-skill accuracy on answer-key cases.")
    if "answer_leaks" in sections:
        cols[1].metric("Answer leaks", sections["answer_leaks"]["leaks"], border=True)
    if "routing" in sections:
        cols[2].metric("Routing accuracy", f"{sections['routing']['skill_accuracy']:.0%}", border=True)
    if "critic_logic" in sections:
        cols[3].metric("Critic checks", f"{sections['critic_logic']['passed']}/{sections['critic_logic']['total']}",
                       border=True)
    with st.container(border=True):
        st.markdown(st.session_state.bench_markdown)
    with st.container(horizontal=True):
        st.download_button("Download Markdown", st.session_state.bench_markdown, "faseeh_benchmark.md",
                           icon=":material/download:")
        st.download_button("Download JSON", st.session_state.bench_json, "faseeh_benchmark.json",
                           icon=":material/download:")
else:
    saved = sorted((PROJECT_ROOT / "docs" / "reports").glob("benchmark_*.md"))
    if not saved:
        st.caption("No saved reports yet. Run a suite above.")
    for path in saved:
        with st.expander(f"Last saved {path.stem.replace('benchmark_', '')} report", icon=":material/description:"):
            st.markdown(path.read_text(encoding="utf-8"))
