import streamlit as st

from app.demo.ui import SKILL_META, get_supervisor, learner_id, logo_data_uri

sup = get_supervisor()
summary = sup.summary(learner_id())
placement = sup.placement.latest_report(learner_id())

st.html(f"""
<div class="fz-hero with-logo">
  <img class="fz-hero-logo" src="{logo_data_uri('dark')}" alt="" aria-hidden="true">
  <div class="fz-hero-text">
  <div class="fz-tag">رحلتك نحو إتقان اللغة العربية</div>
  <h1>Your journey to Arabic fluency</h1>
  <p>Faseeh teaches Modern Standard Arabic through reading, writing, listening and speaking.
  Specialist AI tutors choose your next exercise, and every assessment is checked by a reviewer
  before it changes your progress.</p>
  </div>
</div>
""")

level_col, place_col, done_col = st.columns(3)
level_col.metric("Estimated level", summary["level"], border=True,
                 help="Overall CEFR estimate. Each skill also has its own level.")
if placement:
    place_col.metric("Placement test", f"Done · {placement.overall_level or '–'}", border=True,
                     help=f"Completed {placement.completed_at[:10]}. You can retake it any time.")
else:
    place_col.metric("Placement test", "Not taken", border=True,
                     help="Take it to get a starting level for each skill.")
done_col.metric("Activities completed", sum(summary["approved_attempts_by_skill"].values()), border=True,
                help="Answers reviewed and approved. Answers waiting for review are not counted.")

if not placement and summary["attempts"] == 0:
    with st.container(border=True, horizontal=True, vertical_alignment="center"):
        st.markdown(":material/flag: **New here?** The placement test takes about 15 minutes and gives "
                    "you a starting level for each skill.")
        st.page_link("app_pages/placement.py", label="Take the placement test", icon=":material/arrow_forward:")

st.subheader("The four skills")
grid = st.grid(4, min_column_width=220, gap="medium")
for skill in ("reading", "writing", "listening", "speaking"):
    meta = SKILL_META[skill]
    with grid.cell():
        with st.container(border=True, height="stretch"):
            st.markdown(f"### {meta['icon']} {meta['label']}")
            st.html(f'<div class="fz-ar fz-accent-ar" style="font-size:1.15rem;margin-top:-.6rem">{meta["arabic"]}</div>')
            st.caption(meta["blurb"])
            done = summary["approved_attempts_by_skill"][skill]
            st.progress(summary["mastery"][skill],
                        text=f"Level {summary['skill_levels'][skill]} · {done} completed")
            st.page_link(meta["page"], label=f"Practise {meta['label'].lower()}", icon=":material/arrow_forward:")

left, right = st.columns([0.55, 0.45], gap="large")
with left:
    st.subheader("Recommended next")
    recommendations = sup.recommendations(learner_id())
    if not recommendations:
        st.caption("Recommendations appear after your first exercises.")
    for item in recommendations[:4]:
        meta = SKILL_META.get(item["skill"], {})
        with st.container(border=True, horizontal=True, vertical_alignment="center"):
            st.markdown(f"{meta.get('icon', ':material/star:')} **{meta.get('label', item['skill'])}** — {item['reason']}")
            if meta.get("page"):
                st.page_link(meta["page"], label="Start", icon=":material/arrow_forward:")
with right:
    st.subheader("Recent activity")
    state = sup.get_state(learner_id())
    if not state.history:
        st.caption("Nothing yet. Your completed exercises will appear here.")
    for entry in list(reversed(state.history))[:5]:
        meta = SKILL_META.get(entry.get("skill", ""), {})
        outcome = ("waiting for review" if not entry.get("approved")
                   else "correct" if entry.get("correct") else "not correct")
        st.markdown(f"{meta.get('icon', ':material/circle:')} {meta.get('label', entry.get('skill'))} · {outcome}  \n"
                    f":gray[{str(entry.get('timestamp', ''))[:16].replace('T', ' ')}]")

st.subheader("Vocabulary and grammar")
vocab_col, grammar_col = st.columns(2)
with vocab_col:
    with st.container(border=True):
        vocab = summary["vocabulary"]
        st.markdown(f"**:material/translate: Vocabulary** · {vocab['known']} known of {vocab['tracked']} practised")
        st.caption(f"{len(vocab['due'])} word(s) due for review" if vocab["tracked"] else "No words practised yet.")
        st.page_link("app_pages/vocab_grammar.py", label="Practise words", icon=":material/arrow_forward:")
with grammar_col:
    with st.container(border=True):
        weak = summary["grammar_weaknesses"]
        st.markdown(f"**:material/rule: Grammar** · {len(summary['grammar'])} topic(s) practised")
        st.caption(("Worth another look: " + ", ".join(t.replace("_", " ") for t in weak)) if weak
                   else "No weak topics so far.")
        st.page_link("app_pages/vocab_grammar.py", label="Study grammar", icon=":material/arrow_forward:")
