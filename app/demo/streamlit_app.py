"""Faseeh Streamlit app.

    streamlit run app/demo/streamlit_app.py      (run from the repository root)

Learner pages (placement test, the four skills, vocabulary & grammar, progress) and developer
pages (multi-agent testing, datasets, benchmarks, system health) on top of the same Supervisor
and SQLite learner database as the FastAPI backend.
"""

from __future__ import annotations

import sys
from pathlib import Path

import streamlit as st

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.demo.ui import (STATIC, developer_mode, get_supervisor, inject_style, llm_ready,  # noqa: E402
                         speech_ready, theme_type)
from app.speech.stt import preload_stt_in_background  # noqa: E402

st.set_page_config(page_title="Faseeh · فصيح", page_icon=str(STATIC / "faseeh_icon.png"),
                   layout="wide", initial_sidebar_state="auto")

if "learner_id" not in st.session_state:
    st.session_state.learner_id = "demo_student"
if "tts_rate" not in st.session_state:
    st.session_state.tts_rate = 0.9

inject_style()
# Load the Whisper model in the background (once per process) so the first recording is fast.
preload_stt_in_background()
# Calligraphic wordmark in the header, in the theme's ink colour (the full logo is on the Overview banner).
wordmark = "faseeh_wordmark_dark.png" if theme_type() == "dark" else "faseeh_wordmark.png"
st.logo(str(STATIC / wordmark), size="large")

PAGES = {
    "Learn": [
        st.Page("app_pages/overview.py", title="Overview", icon=":material/home:", default=True,
                help="Your learning space: four skills, your level, recent activity and what to do next."),
        st.Page("app_pages/placement.py", title="Placement test", icon=":material/flag:",
                help="A short adaptive test that estimates your level in each of the four skills."),
        st.Page("app_pages/reading.py", title="Reading", icon=":material/menu_book:",
                help="Read Arabic words, sentences and passages and answer questions."),
        st.Page("app_pages/writing.py", title="Writing", icon=":material/edit_note:",
                help="Translate, take dictation and write short texts with feedback."),
        st.Page("app_pages/listening.py", title="Listening", icon=":material/headphones:",
                help="Listen to recorded Arabic and choose what you heard."),
        st.Page("app_pages/speaking.py", title="Speaking", icon=":material/mic:",
                help="Record yourself reading aloud or answering a scenario."),
        st.Page("app_pages/vocab_grammar.py", title="Vocabulary & grammar", icon=":material/translate:",
                help="Look up and practise words, and study MSA grammar topics."),
        st.Page("app_pages/progress.py", title="My progress", icon=":material/insights:",
                help="Your levels, mastery, recent attempts and recommendations."),
    ],
    "Developer": [
        st.Page("app_pages/dev_multi_agent.py", title="Multi-agent testing", icon=":material/account_tree:",
                help="Send a request to the Supervisor, inspect each agent, the Critic and the graph trace."),
        st.Page("app_pages/dev_datasets.py", title="Datasets", icon=":material/database:",
                help="Approved content coverage, sources and licences, and content validation."),
        st.Page("app_pages/dev_benchmark.py", title="Benchmark & evaluation", icon=":material/analytics:",
                help="Run the offline or live evaluation suite and export the report."),
        st.Page("app_pages/dev_health.py", title="System health", icon=":material/monitor_heart:",
                help="Configuration, agents, speech, NLP and database status."),
    ],
}
# Learners only see the learning pages. The developer pages (agent traces, datasets, benchmarks,
# system health) appear when developer mode is on: sidebar toggle, ?dev=1 or FASEEH_DEVELOPER_MODE.
visible = PAGES if developer_mode() else {"Learn": PAGES["Learn"]}
page = st.navigation(visible, position="sidebar", expanded=True)

with st.sidebar:
    st.html('<div class="fz-ar fz-accent-ar" style="font-size:1.05rem;margin-top:-.4rem">'
            'رحلتك نحو إتقان اللغة العربية</div>')
    with st.container(border=True):
        st.caption("Learner profile")
        name = st.text_input("Learner name", key="learner_input", value=st.session_state.learner_id,
                             label_visibility="collapsed", placeholder="Your learner name")
        if name.strip() and name.strip() != st.session_state.learner_id:
            st.session_state.learner_id = name.strip()
            st.rerun()
        try:
            state = get_supervisor().get_state(st.session_state.learner_id)
            source = {"placement": "placement test", "self_selected": "chosen",
                      "estimated": "estimated"}.get(state.level_source, state.level_source)
            st.markdown(f":material/school: Level **{state.level.value}** · {source}")
        except Exception as exc:  # noqa: BLE001 - keep the sidebar usable; the page shows details
            st.caption(f"Profile unavailable: {type(exc).__name__}")
    st.caption("Modern Standard Arabic · English guidance")
    if st.toggle("Developer mode", key="dev_mode",
                 help="Shows agent traces, timings, speech-recognition details, Critic checks and the "
                      "developer pages. Learners do not need this."):
        ai, (speech, _) = llm_ready(), speech_ready()
        st.caption(("AI tutor ready" if ai else "AI tutor offline") + " · "
                   + ("speech ready" if speech else "speech offline"))

page.run()
