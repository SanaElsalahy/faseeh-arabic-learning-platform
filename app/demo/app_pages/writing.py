import streamlit as st

from app.demo.ui import llm_ready, page_header, practice
from app.schemas.responses import Skill

page_header("Writing", eyebrow="Practice", arabic_title="الكتابة",
            subtitle="Translate, take dictation, or write freely. Free writing is scored with a rubric "
                     "and the corrections quote your own words.")
if not llm_ready():
    st.caption(":material/info: The AI tutor is offline, so free writing will be saved for teacher review. "
               "Translation and dictation are still checked instantly.")
practice(Skill.writing, tasks=["translate_to_arabic", "dictation", "free_writing"])
