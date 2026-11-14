import streamlit as st

from app.demo.ui import page_header, practice, speech_ready
from app.schemas.responses import Skill

page_header("Speaking", eyebrow="Practice", arabic_title="المحادثة",
            subtitle="Record yourself with the microphone, or type what you said.")
ready, detail = speech_ready()
with st.expander("What is measured", icon=":material/info:"):
    st.markdown(
        "- **Measured:** how many target words the speech recogniser understood (word accuracy), "
        "and for scenarios task completion, grammar and vocabulary from the transcript.\n"
        "- **Hint only:** how confident the recogniser was about each word.\n"
        "- **Not measured:** pronunciation itself. That needs phonetic analysis Faseeh does not have yet.")
    st.caption(f"Speech recognition: {detail}" if ready else "Speech recognition is offline; type a transcript instead.")
practice(Skill.speaking, tasks=["read_aloud", "repeat_after_audio", "scenario"])
