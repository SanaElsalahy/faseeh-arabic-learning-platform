import streamlit as st

from app.demo.ui import page_header, practice
from app.schemas.responses import Skill

page_header("Listening", eyebrow="Practice", arabic_title="الاستماع",
            subtitle="Play the recording as often as you like, then choose the sentence you heard. "
                     "The transcript is shown only after you answer.")
practice(Skill.listening, tasks=["listen_and_choose"])
