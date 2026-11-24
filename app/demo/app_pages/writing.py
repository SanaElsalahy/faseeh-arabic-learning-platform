import streamlit as st

from app.demo.ui import llm_ready, page_header, practice
from app.schemas.responses import Skill

page_header("Writing", eyebrow="Practice", arabic_title="الكتابة",
            subtitle="Translate, take dictation, or write freely. Free writing gets feedback on content, "
                     "grammar, vocabulary and spelling, with corrections that quote your own words.")
if not llm_ready():
    st.caption(":material/info: Free writing is saved for a teacher to review at the moment. "
               "Translation and dictation are still checked instantly.")
practice(Skill.writing, tasks=["translate_to_arabic", "dictation", "free_writing"])
