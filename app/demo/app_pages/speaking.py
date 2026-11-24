import streamlit as st

from app.demo.ui import developer_mode, page_header, practice, speech_ready
from app.schemas.responses import Skill

page_header("Speaking", eyebrow="Practice", arabic_title="المحادثة",
            subtitle="Record yourself with the microphone, or type what you said.")
ready, detail = speech_ready()
with st.expander("What is checked", icon=":material/info:"):
    st.markdown(
        "- **Checked:** which of the target words came through clearly, and for conversations whether "
        "you completed the task, with feedback on grammar and vocabulary.\n"
        "- **Tips only:** words that were hard to understand, so you can practise them again.\n"
        "- **Not graded yet:** pronunciation itself.")
    if not ready:
        st.caption("Recording is not available right now; you can type what you said instead.")
    if developer_mode():
        st.caption(f"Speech recognition: {detail}" if ready else f"Speech recognition offline: {detail}")
practice(Skill.speaking, tasks=["read_aloud", "repeat_after_audio", "scenario"])
