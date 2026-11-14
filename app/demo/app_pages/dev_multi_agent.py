import streamlit as st

from app.agents.graph import graph_definition
from app.demo.ui import SKILL_META, TASK_LABELS, answer_controls, get_supervisor, learner_id, page_header, \
    needs_selection, public_activity, show_activity, show_result, submit_answer
from app.content.models import CEFR_LEVELS
from app.schemas.responses import ProficiencyLevel, Skill

sup = get_supervisor()
page_header("Multi-agent testing", eyebrow="Developer",
            subtitle="Drive the Supervisor graph directly and inspect every agent decision, the Critic "
                     "checks and the step-by-step trace. Uses the learner in the sidebar.")

tab = st.segmented_control("View", ["Supervisor request", "Agent inspector", "Graph"],
                           default="Supervisor request", key="dev_view", label_visibility="collapsed")

if tab == "Graph":
    definition = graph_definition()
    st.markdown("**Select flow** · " + " → ".join(definition["select_flow"]))
    st.markdown("**Submit flow** · " + " → ".join(definition["submit_flow"]))
    st.dataframe([{"skill": k, "agent": v, "class": type(sup.agents[Skill(k)]).__name__}
                  for k, v in definition["agents"].items()], hide_index=True, alt="Agents in the graph")
    st.caption(f"Critic decisions: {', '.join(definition['critic_decisions'])} · "
               f"max revisions: {sup.max_revisions}")
    st.stop()

if tab == "Supervisor request":
    with st.form("dev_request_form"):
        message = st.text_input("Learner request (English or Arabic)", "I want to practise B1 grammar")
        sent = st.form_submit_button("Send to the Supervisor", icon=":material/send:", type="primary")
    if sent:
        try:
            st.session_state.dev_request = sup.handle_request(learner_id(), message)
            st.session_state.pop("dev_request_result", None)
        except LookupError as exc:
            st.error(str(exc), icon=":material/error:")
    output = st.session_state.get("dev_request")
    if not output:
        st.stop()
    intent = output["intent"]
    with st.container(horizontal=True, gap="small"):
        st.badge(f"skill: {intent.get('skill') or '–'}", color="primary")
        st.badge(f"level: {intent.get('level') or 'learner level'}", color="gray")
        st.badge(f"task: {intent.get('task') or 'any'}", color="gray")
        st.badge(f"method: {intent.get('method')}", color="gray")
    st.caption(output["message"])
    if output.get("trace"):
        st.dataframe([{"step": s["node"], "ms": s["ms"],
                       "details": ", ".join(f"{k}={v}" for k, v in s.items() if k not in ("node", "ms"))}
                      for s in output["trace"]], hide_index=True, alt="Supervisor selection steps")
    activity = output.get("activity")
    if activity is None:
        st.stop()
    activity = sup.find_activity(activity.activity_id)
else:
    with st.container(horizontal=True, vertical_alignment="bottom"):
        skill = Skill(st.selectbox("Agent", [s.value for s in Skill], format_func=lambda s: SKILL_META[s]["label"],
                                   key="dev_skill", width=200))
        level = st.selectbox("Level", CEFR_LEVELS, key="dev_level", width=120)
        tasks = sorted({a.task for a in sup.agents[skill].pool(level) if a.task})
        task = st.selectbox("Task", ["any"] + tasks, key="dev_task", width=220,
                            format_func=lambda t: TASK_LABELS.get(t, t))
        fetch = st.button("Get activity", icon=":material/play_arrow:", type="primary", key="dev_fetch")
    if fetch:
        try:
            output = sup.run_select(learner_id(), skill=skill, level=ProficiencyLevel(level),
                                    task=None if task == "any" else task)
            st.session_state.dev_activity = output["activity"].activity_id
            st.session_state.dev_select_trace = output["trace"]
            st.session_state.pop("dev_request_result", None)
        except LookupError as exc:
            st.error(str(exc), icon=":material/search_off:")
    if "dev_activity" not in st.session_state:
        st.caption("Choose an agent, level and task, then get an activity.")
        st.stop()
    activity = sup.find_activity(st.session_state.dev_activity)

with st.container(border=True):
    show_activity(activity)
    given = answer_controls(activity, f"dev_{activity.activity_id}")
    if st.button("Submit through the graph", type="primary", icon=":material/send:",
                 disabled=needs_selection(activity) and not given,
                 key=f"dev_submit_{activity.activity_id}"):
        outcome = submit_answer(activity, given) if given else None
        if not given:
            st.warning("Enter an answer first.", icon=":material/edit:")
        if outcome is not None:
            st.session_state.dev_request_result = outcome
with st.expander("Activity as the learner receives it (no answer keys)", icon=":material/data_object:"):
    st.json(public_activity(activity), expanded=False)
with st.expander("Answer key (developer only)", icon=":material/key:"):
    st.write({"expected_answer": activity.expected_answer, "accepted_answers": activity.accepted_answers,
              "transcript": activity.transcript, "english": activity.english})
if st.session_state.get("dev_request_result"):
    show_result(st.session_state.dev_request_result, developer=True)
