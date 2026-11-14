import streamlit as st

from app.demo.ui import (SKILL_META, answer_controls, get_supervisor, learner_id, needs_selection,
                        page_header, show_activity)
from app.placement.engine import ITEMS_PER_SKILL, PLACEMENT_SKILLS
from app.schemas.responses import Skill
from app.speech.stt import STTError, STTUnavailable

sup = get_supervisor()
KEY = f"placement_view_{learner_id()}"
view = st.session_state.get(KEY)

page_header("Placement test", eyebrow="Assessment", arabic_title="اختبار تحديد المستوى",
            subtitle="A short adaptive test. Questions get harder after a correct answer and easier "
                     "after a mistake, so it stays short. The result is an estimate, not a certificate.")


def start() -> None:
    st.session_state[KEY] = sup.placement.start(learner_id())


def report_screen(report: dict) -> None:
    st.html('<div class="fz-eyebrow">Your result</div>')
    title = report["overall_level"] or "Not enough answers"
    st.header(f"Starting level: {title}")
    if report["status"] == "partial":
        st.caption("You finished early, so some skills have no estimate yet.")
    grid = st.grid(4, min_column_width=180)
    for skill in PLACEMENT_SKILLS:
        estimate = report["estimates"][skill]
        meta = SKILL_META[skill]
        with grid.cell():
            if estimate["level"]:
                st.metric(f"{meta['label']}", estimate["level"], border=True,
                          help=f"{estimate['correct']} of {estimate['items']} correct · "
                               f"{round(estimate['confidence'] * 100)}% confidence")
                st.progress(estimate["confidence"], text=f"Confidence {round(estimate['confidence'] * 100)}%")
            else:
                st.metric(f"{meta['label']}", "–", border=True, help=estimate["note"])
                st.caption(estimate["note"])
    strengths, improve = st.columns(2)
    with strengths:
        with st.container(border=True):
            st.markdown("**:material/trending_up: Strengths**")
            st.write(", ".join(s.capitalize() for s in report["strengths"]) or "Your skills are evenly matched.")
    with improve:
        with st.container(border=True):
            st.markdown("**:material/construction: Areas to improve**")
            st.write(", ".join(s.capitalize() for s in report["weaknesses"]) or "No skill stands out as weaker.")
    if report.get("recommendations"):
        st.subheader("Recommended next steps")
        for item in report["recommendations"][:4]:
            meta = SKILL_META.get(item["skill"], {})
            with st.container(border=True, horizontal=True, vertical_alignment="center"):
                st.markdown(f"{meta.get('icon', '')} **{meta.get('label', item['skill'])}** — {item['reason']}")
                if meta.get("page"):
                    st.page_link(meta["page"], label="Start", icon=":material/arrow_forward:")
    with st.expander("How this was estimated", icon=":material/info:"):
        st.write(report["explanation"])
        st.caption(report["disclaimer"])
    with st.container(horizontal=True):
        st.page_link("app_pages/overview.py", label="Go to my overview", icon=":material/home:")
        st.button("Take the test again", on_click=start, icon=":material/restart_alt:", key="placement_retake")


if view is None:
    latest = sup.placement.latest_report(learner_id())
    with st.container(border=True):
        st.subheader("How it works")
        steps = st.grid(4, min_column_width=170)
        for number, skill in enumerate(PLACEMENT_SKILLS, start=1):
            meta = SKILL_META[skill]
            with steps.cell():
                st.markdown(f"**{number}. {meta['icon']} {meta['label']}**")
                st.caption(f"{ITEMS_PER_SKILL[skill]} {'prompts' if skill == 'writing' else 'questions'}")
        st.caption("About 15 minutes. You can skip a question (it counts as incorrect) or finish early. "
                   "Writing and the speaking scenario are scored by the AI tutor; without it they are "
                   "saved for a teacher and do not count towards the estimate.")
        st.button("Retake the placement test" if latest else "Start the placement test", type="primary",
                  icon=":material/flag:", on_click=start, key="placement_start")
    if latest:
        report_screen(latest.model_dump(mode="json"))
    st.stop()

if view["status"] != "in_progress":
    report_screen(view["report"])
    st.stop()

# ---------------------------------------------------------------- in progress
progress = view["progress"]
st.progress(progress["answered"] / max(1, progress["planned"]),
            text=f"Question {progress['answered'] + 1} of {progress['planned']}")
with st.container(horizontal=True, gap="small"):
    for skill in PLACEMENT_SKILLS:
        part = progress["by_skill"][skill]
        current = skill == view["current_skill"]
        icon = ":material/check_circle:" if part["done"] else (":material/radio_button_checked:" if current
                                                               else ":material/radio_button_unchecked:")
        st.badge(f"{SKILL_META[skill]['label']} {part['answered']}/{part['planned']}", icon=icon,
                 color="primary" if current else ("green" if part["done"] else "gray"))
if view.get("last"):
    last = view["last"]
    st.caption("Previous question: " + ("saved for review" if last["held_for_review"]
                                         else "skipped" if last["skipped"]
                                         else "correct" if last["correct"] else "not correct")
               + ". Previous answers cannot be changed, because each question is chosen from the one before.")
    if last["skill"] in ("writing", "speaking") and last["correct"] is False and last.get("evidence"):
        # Production answers: say why (too short, not Arabic...). Keyed items stay silent so the
        # test does not reveal answers.
        st.caption("Why: " + last["evidence"].split(". ")[0].rstrip(".") + ".")

activity = sup.find_activity(view["activity"]["activity_id"])
round_key = f"pl_{view['session_id']}_{progress['answered']}"
with st.container(border=True):
    show_activity(activity)
    given = answer_controls(activity, round_key)
    with st.container(horizontal=True):
        submit = st.button("Submit answer", type="primary", icon=":material/send:",
                           disabled=needs_selection(activity) and not given, key=f"{round_key}_submit")
        skip = st.button("Skip question", icon=":material/skip_next:", key=f"{round_key}_skip")
        finish = st.button("Finish early", icon=":material/stop_circle:", key=f"{round_key}_finish")

if submit and not given:
    st.warning("Write or record your answer first, or skip the question.", icon=":material/edit:")
try:
    if submit and given:
        with st.spinner("Saving your answer..."):
            st.session_state[KEY] = sup.placement.answer(
                view["session_id"], activity.activity_id, given.get("answer"), given.get("transcript"),
                audio_bytes=given.get("audio"), audio_filename="recording.wav" if given.get("audio") else None)
        st.rerun()
    if skip:
        st.session_state[KEY] = sup.placement.answer(view["session_id"], activity.activity_id, skip=True)
        st.rerun()
    if finish:
        st.session_state[KEY] = sup.placement.finish(view["session_id"])
        st.rerun()
except (STTUnavailable, STTError) as exc:
    st.error(str(exc), icon=":material/mic_off:", title="Speech recognition")
except ValueError as exc:
    st.error(str(exc), icon=":material/error:")
