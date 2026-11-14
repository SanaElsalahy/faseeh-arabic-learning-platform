import html

import pandas as pd
import streamlit as st

from app.demo.ui import SKILL_META, get_supervisor, learner_id, page_header

sup = get_supervisor()
summary = sup.summary(learner_id())
state = sup.get_state(learner_id())

page_header("My progress", eyebrow="Progress", arabic_title="تقدّمي",
            subtitle="Everything here comes from your own reviewed answers. Nothing is simulated.")

overall, done, pending, words = st.columns(4)
overall.metric("Overall level", summary["level"], border=True,
               help={"placement": "Set by your placement test, then updated by practice.",
                     "self_selected": "The level you chose, then updated by practice.",
                     "estimated": "Estimated from your practice."}.get(summary["level_source"]))
done.metric("Completed", sum(summary["approved_attempts_by_skill"].values()), border=True)
pending.metric("Waiting for review", summary["pending_review"], border=True,
               help="Answers a teacher or the AI reviewer still needs to check. They do not change your mastery.")
words.metric("Words known", summary["vocabulary"]["known"], border=True)

if summary["attempts"] == 0 and state.placement is None:
    st.info("You have not practised yet. Take the placement test or start any skill, and your progress "
            "will appear here.", icon=":material/flag:", title="A fresh start")
    st.page_link("app_pages/placement.py", label="Take the placement test", icon=":material/arrow_forward:")
    st.stop()

st.subheader("Skills")
rows = []
for skill in ("reading", "writing", "listening", "speaking", "vocabulary", "grammar"):
    accuracy = summary["accuracy_by_skill"][skill]
    rows.append({"skill": SKILL_META[skill]["label"], "level": summary["skill_levels"][skill],
                 "mastery": summary["mastery"][skill],
                 "completed": summary["approved_attempts_by_skill"][skill],
                 "accuracy": f"{round(accuracy * 100)}%" if accuracy is not None else "–"})
st.dataframe(pd.DataFrame(rows), hide_index=True, alt="Level, mastery and accuracy per skill",
             column_config={
                 "skill": st.column_config.TextColumn("Skill"),
                 "level": st.column_config.TextColumn("Level"),
                 "mastery": st.column_config.ProgressColumn("Mastery", min_value=0.0, max_value=1.0, format="percent"),
                 "completed": st.column_config.NumberColumn("Completed"),
                 "accuracy": st.column_config.TextColumn("Correct"),
             })
st.caption("Mastery is a running estimate (Bayesian knowledge tracing) that only changes when the "
           "Critic approves an answer. Levels: A1 below 35%, A2 to 50%, B1 to 65%, B2 to 78%, C1 to 90%.")

if state.placement:
    with st.container(border=True):
        st.markdown(f"**:material/flag: Placement test** · overall {state.placement.get('overall_level') or '–'}")
        st.caption(" · ".join(f"{SKILL_META[s]['label']} {lvl or '–'}"
                              for s, lvl in state.placement.get("skill_levels", {}).items()))

left, right = st.columns([0.58, 0.42], gap="large")
with left:
    st.subheader("Recent attempts")
    history = list(reversed(state.history))[:15]
    if history:
        st.dataframe(
            pd.DataFrame([{
                "when": str(h.get("timestamp", ""))[:16].replace("T", " "),
                "skill": SKILL_META.get(h.get("skill", ""), {}).get("label", h.get("skill")),
                "result": ("waiting for review" if not h.get("approved")
                           else "correct" if h.get("correct") else "not correct"),
                "your answer": (h.get("answer") or "")[:60],
            } for h in history]), hide_index=True, alt="Your most recent attempts")
    else:
        st.caption("No attempts yet.")
with right:
    st.subheader("What to work on")
    recommendations = sup.recommendations(learner_id())
    for item in recommendations[:5]:
        meta = SKILL_META.get(item["skill"], {})
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(f"{meta.get('icon', '')} {item['reason']}")
            if meta.get("page"):
                st.page_link(meta["page"], label="Go", icon=":material/arrow_forward:")
    if summary["grammar_weaknesses"]:
        st.markdown("**Grammar topics to revisit**")
        with st.container(horizontal=True, gap="small"):
            for topic in summary["grammar_weaknesses"]:
                st.badge(topic.replace("_", " "), color="orange")
    if summary["vocabulary"]["due"]:
        st.markdown("**Words due for review**")
        st.html('<div class="fz-ar" style="font-size:1.2rem">' + " · ".join(html.escape(w) for w in summary["vocabulary"]["due"][:12]) + "</div>")
