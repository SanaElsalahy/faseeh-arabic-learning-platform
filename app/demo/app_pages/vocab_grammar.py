import html

import streamlit as st

from app.demo.ui import arabic, get_supervisor, learner_id, page_header, practice, render_lesson
from app.schemas.responses import Skill

sup = get_supervisor()
page_header("Vocabulary & grammar", eyebrow="Support skills", arabic_title="المفردات والقواعد",
            subtitle="Words and grammar feed all four skills. Words you miss come back sooner.")

mode = st.segmented_control("Section", ["Vocabulary", "Grammar"], default="Vocabulary", key="vg_mode",
                            label_visibility="collapsed")

if mode == "Grammar":
    agent = sup.agents[Skill.grammar]
    with st.expander("All grammar topics", icon=":material/list:"):
        st.dataframe([{"level": t["level"], "topic": t["title"], "exercises": t["exercises"],
                       "status": "team draft" if t["review_status"] == "team_draft" else "approved"}
                      for t in agent.topics()], hide_index=True, alt="Grammar topics by level")
    activity_id = st.session_state.get("practice_grammar_activity")
    if activity_id:
        activity = sup.find_activity(activity_id)
        if activity is not None:
            with st.expander(f"Lesson: {activity.details.get('title', 'grammar topic')}",
                             icon=":material/school:", expanded=st.session_state.get("practice_grammar_response") is None):
                render_lesson(agent.lesson(activity) or {})
    practice(Skill.grammar, tasks=[])
else:
    agent = sup.agents[Skill.vocabulary]
    state = sup.get_state(learner_id())
    report = agent.mastery_report(state)
    known, learning, due = st.columns(3)
    known.metric("Known", len(report["known"]), border=True, help="Answered correctly 3 times in a row.")
    learning.metric("Learning", len(report["learning"]), border=True)
    due.metric("Due for review", len(report["due_for_review"]), border=True,
               help="Spaced repetition: these words are served first.")
    with st.container(border=True):
        query = st.text_input("Look up a word", placeholder="مدرسة · school", key="vocab_query",
                              icon=":material/search:")
        if query.strip():
            hits = agent.search(query.strip(), limit=12)
            if not hits:
                st.caption("No approved entry matches. Try the word without vowel marks.")
            for hit in hits:
                with st.container(horizontal=True, vertical_alignment="center"):
                    st.html(f'<div class="fz-ar" style="font-size:1.4rem;font-weight:600;min-width:7rem">{html.escape(hit["lemma"])}</div>')
                    st.markdown(f"**{hit['english']}**  \n:gray[{hit['part_of_speech']} · {hit['level']}]")
                if hit.get("example"):
                    arabic(hit["example"]["arabic"], small=True)
                    st.caption(hit["example"].get("english", ""))
    practice(Skill.vocabulary, tasks=["recognise", "ar_to_en", "en_to_ar"])
