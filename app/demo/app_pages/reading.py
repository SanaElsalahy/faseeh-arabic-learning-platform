import streamlit as st

from app.demo.ui import page_header, practice
from app.schemas.responses import Skill

page_header("Reading", eyebrow="Practice", arabic_title="القراءة",
            subtitle="Read the Arabic text, then answer. Translations appear after you answer.")
practice(Skill.reading, tasks=["word_meaning", "read_sentence", "comprehension"])
