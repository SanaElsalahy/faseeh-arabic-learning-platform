import streamlit as st

from app.config import public_status
from app.demo.ui import content_stats, get_supervisor, page_header
from app.integrations.gemini_client import _cooldown, effective_model
from app.integrations.llm import get_llm
from app.services import arabic_nlp
from app.speech.stt import stt_status
from app.speech.tts import tts_status

sup = get_supervisor()
page_header("System health", eyebrow="Developer",
            subtitle="Configuration and service status. Secrets are shown only as configured or missing.")

llm, stt, tts, nlp = get_llm(), stt_status(), tts_status(), arabic_nlp.status()
repo = sup.memory.repository
cols = st.columns(4)
cols[0].metric("AI tutor", "Ready" if llm.available() else "Offline", border=True,
               help=f"Model in use: {effective_model() if llm.available() else '–'}")
cols[1].metric("Speech recognition", "Ready" if stt["available"] else "Offline", border=True, help=stt["detail"])
cols[2].metric("Arabic NLP", nlp["backend"], border=True, help=nlp.get("install_hint") or nlp.get("morphology_db"))
cols[3].metric("Learner database", "SQLite" if repo is not None else "Memory only", border=True)

st.subheader("Agents")
st.dataframe([{"skill": skill.value, "agent": type(agent).__name__} for skill, agent in sup.agents.items()]
             + [{"skill": "review", "agent": type(sup.critic).__name__},
                {"skill": "progress", "agent": type(sup.progress).__name__},
                {"skill": "placement", "agent": type(sup.placement).__name__}],
             hide_index=True, alt="Agents loaded in the Supervisor")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Configuration")
    st.dataframe([{"setting": k, "value": str(v)} for k, v in public_status().items()],
                 hide_index=True, alt="Configuration without secrets")
with right:
    st.subheader("Services")
    rows = [{"service": "Gemini model in use", "status": effective_model() if llm.available() else "not configured"},
            {"service": "Models cooling down", "status": ", ".join(_cooldown) or "none"},
            {"service": "Speech-to-text", "status": stt["detail"]},
            {"service": "Whisper model cached", "status": str(stt.get("model_cached", "n/a"))},
            {"service": "Text-to-speech", "status": tts["detail"]},
            {"service": "CAMeL morphology", "status": nlp.get("morphology_db") or "fallback (lexicon)"}]
    st.dataframe(rows, hide_index=True, alt="Service status")
    if repo is not None:
        st.subheader("Database rows")
        summary = repo.summary()
        st.dataframe([{"table": t, "rows": n} for t, n in summary["rows"].items()], hide_index=True,
                     alt="Learner database row counts")
        st.caption(f"Schema version {summary['schema_version']} · file {summary['path']}")

stats = content_stats()
st.caption(f"Content: {stats['total_records']} approved records · load issues: {len(stats['load_issues'])}")
