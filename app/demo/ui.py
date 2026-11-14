"""Shared building blocks for the Faseeh Streamlit app.

Pages import from here: the cached Supervisor, the current learner, page headers, Arabic text
blocks, activity and result panels, and the practice flow shared by the four skill pages.
Colours and fonts live in `.streamlit/config.toml`; the small stylesheet below only covers what
the theme cannot express (Arabic typography, the hero banner and keyed accents).
"""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any, Optional

import streamlit as st

from app.agents.supervisor import Supervisor
from app.config import get_settings
from app.content.models import CEFR_LEVELS
from app.content.store import get_content_store
from app.database.repository import SqliteLearnerRepository
from app.integrations.llm import get_llm
from app.schemas.responses import HIDDEN_ACTIVITY_FIELDS, Activity, ProficiencyLevel, Skill
from app.agents.writing_agent import scoring_minimum
from app.speech.stt import STTError, stt_status
from app.speech.tts import TTSError, get_tts

STATIC = Path(__file__).resolve().parent / "static"
SKILL_META: dict[str, dict[str, str]] = {
    "reading": {"label": "Reading", "arabic": "القراءة", "icon": ":material/menu_book:",
                "blurb": "Words, sentences and passages with comprehension questions.",
                "page": "app_pages/reading.py"},
    "writing": {"label": "Writing", "arabic": "الكتابة", "icon": ":material/edit_note:",
                "blurb": "Translation, dictation and guided writing with corrections.",
                "page": "app_pages/writing.py"},
    "listening": {"label": "Listening", "arabic": "الاستماع", "icon": ":material/headphones:",
                  "blurb": "Recorded Arabic speech with questions about what you hear.",
                  "page": "app_pages/listening.py"},
    "speaking": {"label": "Speaking", "arabic": "المحادثة", "icon": ":material/mic:",
                 "blurb": "Read aloud and answer scenarios using your microphone.",
                 "page": "app_pages/speaking.py"},
    "vocabulary": {"label": "Vocabulary", "arabic": "المفردات", "icon": ":material/translate:",
                   "blurb": "Words with meanings, examples and spaced review.",
                   "page": "app_pages/vocab_grammar.py"},
    "grammar": {"label": "Grammar", "arabic": "القواعد", "icon": ":material/rule:",
                "blurb": "MSA grammar topics with rules and exercises.",
                "page": "app_pages/vocab_grammar.py"},
}
TASK_LABELS = {
    "word_meaning": "Word meaning", "read_sentence": "Sentences", "comprehension": "Passages",
    "read_passage": "Passages", "translate_to_arabic": "Translate", "dictation": "Dictation",
    "free_writing": "Free writing", "listen_and_choose": "Listen and choose",
    "read_aloud": "Read aloud", "repeat_after_audio": "Repeat", "scenario": "Scenario",
    "recognise": "Recognise", "ar_to_en": "Arabic → English", "en_to_ar": "English → Arabic",
    "grammar_topic": "Exercise",
}
SOURCE_LABELS = {
    "tatoeba": "Tatoeba", "barec": "BAREC corpus", "nahwai": "Nahw.ai recordings",
    "tydiqa": "TyDi QA · Wikipedia", "kaikki": "Wiktionary", "faseeh_team": "Faseeh team",
}

# Only what config.toml cannot do: Arabic typography, the hero, small keyed accents.
# Colours are CSS variables so the same rules work in the light and the dark theme.
PALETTES = {
    "light": {"surface": "#FFFDF8", "text": "#29372F", "muted": "#778176", "border": "#DFE5DC",
              "sage": "#82977B", "gold": "#C5A66A", "accent_ar": "#82977B", "wrong": "#9B4A3A",
              "right": "#344C3D", "hero_from": "#344C3D", "hero_to": "#3E5A48", "hero_text": "#FFFDF8",
              "hero_sub": "#E9EEE5", "hero_tag": "#E9DFC7", "button": "#344C3D", "button_text": "#FFFDF8"},
    "dark": {"surface": "#1D2620", "text": "#E9EEE5", "muted": "#9AA598", "border": "#2F3B33",
             "sage": "#8FAA88", "gold": "#C5A66A", "accent_ar": "#A9C2A6", "wrong": "#E09A88",
             "right": "#BFD4BA", "hero_from": "#24342A", "hero_to": "#2E4335", "hero_text": "#F3F1E8",
             "hero_sub": "#C9D4C5", "hero_tag": "#E9DFC7", "button": "#6F8F72", "button_text": "#FFFFFF"},
}
STYLE = """
<style>
@import url('https://fonts.googleapis.com/css2?family=IBM+Plex+Sans+Arabic:wght@400;500;600;700&display=swap');
.fz-ar { direction: rtl; text-align: right; unicode-bidi: plaintext;
  font-family: 'IBM Plex Sans Arabic', 'Noto Sans Arabic', 'Segoe UI', Tahoma, sans-serif; }
.fz-accent-ar { color: var(--fz-accent-ar); }
.fz-passage { direction: rtl; text-align: right; unicode-bidi: plaintext;
  font-family: 'IBM Plex Sans Arabic', 'Noto Sans Arabic', 'Segoe UI', Tahoma, sans-serif;
  font-size: 1.55rem; line-height: 2.25; color: var(--fz-text); background: var(--fz-surface);
  border: 1px solid var(--fz-border); border-right: 4px solid var(--fz-gold); border-radius: 12px;
  padding: 1.1rem 1.4rem; margin: .4rem 0 .8rem; }
.fz-passage.small { font-size: 1.25rem; line-height: 2; }
.fz-en { font-size: 1.15rem; line-height: 1.7; color: var(--fz-text); background: var(--fz-surface);
  border: 1px solid var(--fz-border); border-left: 4px solid var(--fz-sage); border-radius: 12px;
  padding: .9rem 1.2rem; margin: .4rem 0 .8rem; }
.fz-hero { background: linear-gradient(135deg, var(--fz-hero-from) 0%, var(--fz-hero-to) 100%);
  color: var(--fz-hero-text); border-radius: 18px; padding: 2rem 2.2rem; margin-bottom: .6rem; }
.fz-hero h1 { color: var(--fz-hero-text); font-size: 2.1rem; margin: 0 0 .3rem; font-weight: 650; }
.fz-hero p { color: var(--fz-hero-sub); margin: .2rem 0 0; max-width: 46rem; font-size: 1.02rem; }
.fz-hero .fz-tag { font-family: 'IBM Plex Sans Arabic', sans-serif; direction: rtl; color: var(--fz-hero-tag);
  font-size: 1.35rem; margin-bottom: .4rem; }
.fz-eyebrow { font-size: .74rem; letter-spacing: .12em; text-transform: uppercase; color: var(--fz-muted);
  font-weight: 600; margin-bottom: -.4rem; }
.fz-subtitle-ar { font-family: 'IBM Plex Sans Arabic', sans-serif; color: var(--fz-accent-ar); font-size: 1.25rem;
  direction: rtl; display: inline-block; margin-left: .5rem; }
.fz-correction { direction: rtl; text-align: right; font-family: 'IBM Plex Sans Arabic', sans-serif;
  font-size: 1.1rem; color: var(--fz-text); }
.fz-correction s { color: var(--fz-wrong); } .fz-correction b { color: var(--fz-right); }
.fz-muted { color: var(--fz-muted); font-size: .9rem; }
.fz-q { direction: rtl; text-align: right; font-family: 'IBM Plex Sans Arabic', 'Noto Sans Arabic', sans-serif;
  font-size: 1.55rem; font-weight: 600; color: var(--fz-text); margin: .3rem 0 .2rem; line-height: 1.8; }
.fz-btn { background: var(--fz-button); color: var(--fz-button-text); border: 0; border-radius: 10px;
  padding: .5rem 1rem; cursor: pointer; font-size: .95rem; font-family: Inter, sans-serif; }
.fz-btn.ghost { background: var(--fz-surface); color: var(--fz-text); border: 1px solid var(--fz-border); }
[class*="st-key-fzar_"] [role="radiogroup"] { direction: rtl; gap: .4rem; }
[class*="st-key-fzar_"] [role="radiogroup"] label { direction: rtl; font-family: 'IBM Plex Sans Arabic', sans-serif;
  font-size: 1.22rem; line-height: 1.9; padding: .35rem .7rem; border: 1px solid var(--fz-border);
  border-radius: 10px; background: var(--fz-surface); width: 100%; }
[class*="st-key-fzar_"] textarea, [class*="st-key-fzar_"] input[type="text"] { direction: rtl; text-align: right;
  font-family: 'IBM Plex Sans Arabic', sans-serif; font-size: 1.2rem; line-height: 1.9; }
[class*="st-key-fzen_"] [role="radiogroup"] { gap: .4rem; }
[class*="st-key-fzen_"] [role="radiogroup"] label { font-size: 1.02rem; padding: .35rem .7rem;
  border: 1px solid var(--fz-border); border-radius: 10px; background: var(--fz-surface); width: 100%; }
</style>
"""


# ---------------------------------------------------------------------- services

@st.cache_resource(show_spinner="Starting the Faseeh agents...")
def get_supervisor() -> Supervisor:
    """One Supervisor per server process, sharing the SQLite learner database with the API."""
    settings = get_settings()
    try:
        repository = SqliteLearnerRepository(settings.database_path)
    except Exception:  # noqa: BLE001 - fall back to memory, the overview page reports it
        repository = None
    return Supervisor(repository=repository)


def learner_id() -> str:
    return st.session_state.get("learner_id") or "demo_student"


def theme_type() -> str:
    """'light' or 'dark' from the active Streamlit theme (may lag one rerun after a switch)."""
    try:
        return "dark" if st.context.theme.type == "dark" else "light"
    except Exception:  # noqa: BLE001 - older runtimes / tests without a browser context
        return "light"


def inject_style() -> None:
    palette = PALETTES[theme_type()]
    variables = "".join(f"--fz-{name.replace('_', '-')}: {value};" for name, value in palette.items())
    st.html(f"<style>:root {{ {variables} }}</style>" + STYLE)


def llm_ready() -> bool:
    return get_llm().available()


# ---------------------------------------------------------------------- text helpers

def has_arabic(text: Optional[str]) -> bool:
    return bool(text) and any("؀" <= ch <= "ۿ" for ch in text)


def arabic(text: str, *, small: bool = False) -> None:
    """A learning passage: right-to-left, Arabic typeface, generous line height."""
    if text:
        st.html(f'<div class="fz-passage{" small" if small else ""}" lang="ar" dir="rtl">'
                f'{html.escape(text)}</div>')


def english_block(text: str) -> None:
    if text:
        st.html(f'<div class="fz-en" lang="en">{html.escape(text)}</div>')


def text_block(text: str, *, small: bool = False) -> None:
    (arabic(text, small=small) if has_arabic(text) else english_block(text))


def page_header(title: str, *, eyebrow: str = "", arabic_title: str = "", subtitle: str = "") -> None:
    if eyebrow:
        st.html(f'<div class="fz-eyebrow">{html.escape(eyebrow)}</div>')
    heading = f"{title}"
    st.title(heading)
    if arabic_title:
        st.html(f'<div class="fz-subtitle-ar" lang="ar">{html.escape(arabic_title)}</div>')
    if subtitle:
        st.caption(subtitle)


def level_badge(level: str) -> None:
    st.badge(level, icon=":material/school:", color="primary")


def content_badges(activity: Activity) -> None:
    with st.container(horizontal=True, gap="small"):
        st.badge(activity.level.value, icon=":material/school:", color="primary")
        if activity.task:
            st.badge(TASK_LABELS.get(activity.task, activity.task), color="gray")
        if "synthetic" in (activity.source or ""):
            st.badge("Demonstration item", icon=":material/science:", color="gray")
        elif activity.review_status == "team_draft":
            st.badge("Team draft", icon=":material/edit:", color="orange",
                     help="Written by the Faseeh team; not yet reviewed by a qualified teacher.")
        else:
            st.badge("Approved content", icon=":material/verified:", color="green",
                     help=activity.attribution or None)
        if activity.source and "synthetic" not in activity.source:
            st.badge(SOURCE_LABELS.get(activity.source, activity.source), color="gray",
                     help=activity.license or None)


# ---------------------------------------------------------------------- media

AUDIO_FORMATS = {".wav": "audio/wav", ".mp3": "audio/mpeg", ".ogg": "audio/ogg"}


def audio_path(reference: Optional[str]) -> Optional[Path]:
    if not reference:
        return None
    root = get_settings().audio_dir.resolve()
    path = (root / reference.removeprefix("/audio/")).resolve()
    return path if root in path.parents and path.is_file() else None


def browser_voice(text: str, key: str, label: str = "Play") -> None:
    """Arabic text-to-speech in the learner's browser (TEXT_TO_SPEECH_PROVIDER=browser)."""
    try:
        spec = get_tts().synthesize(text, rate=st.session_state.get("tts_rate", 0.9)).as_dict()
    except TTSError as exc:
        st.caption(f"Text-to-speech unavailable: {exc}")
        return
    payload = json.dumps(spec, ensure_ascii=False)
    safe = "".join(ch if ch.isalnum() else "_" for ch in key)
    st.html(f"""
<div style="display:flex;gap:.5rem;align-items:center;flex-wrap:wrap;font-family:Inter,sans-serif">
  <button id="p{safe}" class="fz-btn">&#9654; {html.escape(label)}</button>
  <button id="s{safe}" class="fz-btn ghost">&#9632; Stop</button>
  <span id="n{safe}" class="fz-muted"></span>
</div>
<script>
(function() {{
  const req = {payload};
  const note = document.getElementById("n{safe}");
  function pick() {{
    const voices = window.speechSynthesis ? speechSynthesis.getVoices() : [];
    for (const h of req.voice_hints) {{ const v = voices.find(v => v.lang && v.lang.toLowerCase().startsWith(h.toLowerCase())); if (v) return v; }}
    return null;
  }}
  document.getElementById("p{safe}").onclick = () => {{
    if (!window.speechSynthesis) {{ note.textContent = "This browser cannot speak text."; return; }}
    const v = pick(); note.textContent = v ? "" : req.fallback_notice;
    const u = new SpeechSynthesisUtterance(req.text); u.lang = req.language; u.rate = req.rate; if (v) u.voice = v;
    speechSynthesis.cancel(); speechSynthesis.speak(u);
  }};
  document.getElementById("s{safe}").onclick = () => window.speechSynthesis && speechSynthesis.cancel();
}})();
</script>""", unsafe_allow_javascript=True)


# ---------------------------------------------------------------------- activity + result

def show_activity(activity: Activity, *, hide_content: bool = False) -> None:
    content_badges(activity)
    arabic_chars = sum(1 for ch in activity.prompt if "؀" <= ch <= "ۿ")
    if arabic_chars > len(activity.prompt) / 3:
        st.html(f'<div class="fz-q" lang="ar" dir="rtl">{html.escape(activity.prompt)}</div>')
    else:
        st.subheader(activity.prompt)
    st.caption(activity.instructions.split(" Level focus:")[0])
    details = activity.details or {}
    if details.get("scenario"):
        st.info(details["scenario"], icon=":material/forum:", title="Scenario")
    if details.get("expected_elements"):
        st.markdown("**Include:** " + " · ".join(details["expected_elements"]))
    path = audio_path(activity.audio_reference)
    if path is not None:
        st.audio(str(path), format=AUDIO_FORMATS.get(path.suffix.lower(), "audio/wav"),
                 alt="Recording of an Arabic sentence spoken by a native speaker")
        speaker = details.get("speaker_note") or "Recorded by a native speaker"
        st.caption(f":material/record_voice_over: {speaker} · replay as often as you like · "
                   "use the player menu to change speed")
    elif activity.audio_reference:
        st.warning("The recording for this item is missing on this machine.")
    if activity.tts_text:
        st.caption("This sentence is read by your browser's Arabic voice.")
        browser_voice(activity.tts_text, key=activity.activity_id, label="Play the sentence")
    if activity.content and not hide_content:
        text_block(activity.content, small=len(activity.content) > 260)
    if activity.rubric:
        with st.expander("How this is assessed", icon=":material/fact_check:"):
            for item in activity.rubric:
                st.markdown(f"- {item}")
    if details.get("min_words"):
        st.caption(f"Aim for at least {details['min_words']} words. Answers shorter than "
                   f"{scoring_minimum(details['min_words'])} words are not scored.")


def answer_controls(activity: Activity, key: str) -> dict[str, Any]:
    """Return the learner's input: {'answer'|'transcript'|'audio': value} (empty dict = nothing yet).

    Controls sit in a keyed container (``fzar_`` for Arabic answers, ``fzen_`` otherwise) so the
    stylesheet can give Arabic answers right-to-left layout and the Arabic typeface.
    """
    safe = "".join(ch if ch.isalnum() else "_" for ch in key)
    if activity.choices:
        st.markdown("**Your answer**")
        with st.container(key=f"{'fzar' if has_arabic(activity.choices[0]) else 'fzen'}_{safe}"):
            choice = st.radio("Your answer", activity.choices, index=None, key=f"{key}_choice",
                              label_visibility="collapsed")
        return {"answer": choice} if choice else {}
    with st.container(key=f"{'fzen' if english_answer(activity) else 'fzar'}_{safe}"):
        return _free_answer(activity, key)


def english_answer(activity: Activity) -> bool:
    """True when the expected answer is English (meaning/translation tasks)."""
    return activity.task in ("ar_to_en", "word_meaning", "read_sentence") or \
        (bool(activity.expected_answer) and not has_arabic(activity.expected_answer))


def _free_answer(activity: Activity, key: str) -> dict[str, Any]:
    if activity.skill == Skill.speaking:
        st.markdown("**Record your answer**")
        recording = st.audio_input("Record with your microphone", key=f"{key}_rec",
                                   label_visibility="collapsed")
        typed = st.text_input("Or type what you said", key=f"{key}_typed",
                              placeholder="اكتب ما قلته…")
        if recording is not None:
            return {"audio": recording.getvalue()}
        return {"transcript": typed} if typed.strip() else {}
    free = activity.task == "free_writing"
    expects_arabic = not english_answer(activity)
    text = st.text_area(
        "Your answer", key=f"{key}_text", height=220 if free else 90,
        placeholder="اكتب إجابتك هنا…" if expects_arabic else "Type your answer…")
    if free:
        live_word_count(key, text, (activity.details or {}).get("min_words"))
    return {"answer": text} if text.strip() else {}


def needs_selection(activity: Activity) -> bool:
    """Multiple-choice items keep Submit disabled until a choice is made.

    Typed answers never disable it: ``st.text_area`` only sends its text to the app when it loses
    focus, so a disabled button would ignore the click that is meant to submit what was typed.
    Clicking the button blurs the box first, so the typed text arrives with the click.
    """
    return bool(activity.choices)


def live_word_count(key: str, text: str, target: Optional[int]) -> None:
    """Word counter that updates while the learner types (Arabic or English).

    The server-side count is the starting value, so the counter is right even without JavaScript;
    the script then follows the text box on every keystroke.
    """
    safe = "".join(ch if ch.isalnum() else "_" for ch in key)
    words = len(text.split())
    goal = int(target) if target else 0
    reached = goal and words >= goal
    initial = f"{words} word{'s' if words != 1 else ''}" + (f" · target {goal}" if goal else "")
    st.html(f"""
<div id="wc_{safe}" class="fz-muted" style="font-family:Inter,sans-serif;font-size:.85rem;
     {'color:var(--fz-right)' if reached else ''}" aria-live="polite">{initial}</div>
<script>
(function() {{
  const goal = {goal};
  const docs = [document];
  try {{ if (window.parent && window.parent.document !== document) docs.push(window.parent.document); }} catch (e) {{}}
  function find(sel) {{ for (const d of docs) {{ const el = d.querySelector(sel); if (el) return el; }} return null; }}
  function label(n) {{ return n + (n === 1 ? " word" : " words") + (goal ? " · target " + goal : ""); }}
  function attach() {{
    const box = find('[class*="st-key-fz"][class*="_{safe}"] textarea');
    if (!box) {{ setTimeout(attach, 150); return; }}
    const update = () => {{
      const out = find("#wc_{safe}");
      if (!out) return;
      const n = box.value.trim() ? box.value.trim().split(/\\s+/).length : 0;
      out.textContent = label(n);
      out.style.color = goal && n >= goal ? "var(--fz-right)" : "";
    }};
    if (!box.dataset.fzCount) {{ box.dataset.fzCount = "1"; box.addEventListener("input", update); }}
    update();
  }}
  attach();
}})();
</script>""", unsafe_allow_javascript=True)


def submit_answer(activity: Activity, given: dict[str, Any]) -> Optional[dict[str, Any]]:
    sup = get_supervisor()
    try:
        with st.spinner("Assessing your answer: agent, then Critic review..."):
            return sup.submit(learner_id(), activity.activity_id, given.get("answer"),
                              transcript=given.get("transcript"), audio_bytes=given.get("audio"),
                              audio_filename="recording.wav" if given.get("audio") else None)
    except STTError as exc:
        st.error(str(exc), icon=":material/mic_off:", title="Speech recognition")
    except KeyError:
        st.error("This activity is no longer available. Get a new one.", icon=":material/error:")
    return None


def show_result(response: dict[str, Any], *, developer: bool = False) -> None:
    result, critic = response["result"], response["critic"]
    decision = critic.decision.value
    with st.container(border=True):
        if decision != "approved":
            st.warning(response["presented_feedback"], icon=":material/hourglass_top:",
                       title="Saved for review")
            st.caption("This answer needs a teacher or the AI reviewer before it counts. "
                       "Your progress has not changed.")
        elif result.correct:
            st.success(result.feedback, icon=":material/check_circle:", title="Well done")
        else:
            st.error(result.feedback, icon=":material/lightbulb:", title="Not quite yet")
        if response.get("transcript"):
            st.markdown("**We heard**")
            arabic(response["transcript"], small=True)
        if decision == "approved" and result.tutor_feedback:
            st.markdown(result.tutor_feedback)
        if result.rubric_scores:
            st.markdown("**Rubric**")
            for criterion, score in result.rubric_scores.items():
                st.progress(min(1.0, max(0.0, score)), text=f"{criterion} · {round(score * 100)}%")
        reveal = response.get("reveal") or {}
        for correction in reveal.get("corrections", []) or []:
            st.html(f'<div class="fz-correction"><s>{html.escape(correction.get("original", ""))}</s> '
                    f'&larr; <b>{html.escape(correction.get("corrected", ""))}</b></div>')
            if correction.get("explanation"):
                st.caption(correction["explanation"])
        for key, label in (("reference_answer", "Answer"), ("target_text", "Target text"),
                           ("transcript", "What the recording says"),
                           ("english_translation", "Translation"), ("meaning", "Meaning"),
                           ("explanation", "Why")):
            value = reveal.get(key)
            if isinstance(value, str) and value and not (key == "reference_answer" and result.correct):
                st.markdown(f"**{label}**")
                text_block(value, small=True)
        metrics = result.metrics or {}
        if isinstance(metrics.get("wer"), (int, float)):
            accuracy = round((1 - float(metrics["wer"])) * 100)
            st.metric("Words recognised", f"{max(0, accuracy)}%", border=True)
            if metrics.get("missing_words"):
                st.caption("Not recognised: " + "، ".join(metrics["missing_words"]))
        if isinstance(metrics.get("word_clarity"), (int, float)):
            st.caption(f"Clarity hint: the recogniser was {round(metrics['word_clarity'] * 100)}% "
                       "confident on average"
                       + (f"; unsure about {'، '.join(metrics['unclear_words'])}" if metrics.get("unclear_words") else "")
                       + ". This is not a pronunciation grade.")
        if result.not_measured:
            st.caption("Not measured: " + "; ".join(result.not_measured))
        with st.expander("How Faseeh decided", icon=":material/account_tree:", expanded=developer):
            st.markdown(f"**Critic decision:** {decision.replace('_', ' ')} · reviewed by "
                        f"{critic.reviewed_by} · progress updated: "
                        f"{'yes' if response['state_updated'] else 'no'}")
            st.caption(result.evidence)
            st.dataframe([{"check": c.name, "passed": c.passed, "detail": c.detail} for c in critic.checks],
                         hide_index=True, alt="Critic checks")
            st.dataframe([{"step": s["node"], "ms": s["ms"],
                           "details": ", ".join(f"{k}={v}" for k, v in s.items() if k not in ("node", "ms"))}
                          for s in response["trace"]], hide_index=True, alt="Supervisor graph steps")
            if developer and metrics:
                st.json(metrics, expanded=False)


# ---------------------------------------------------------------------- practice flow

def practice(skill: Skill, *, tasks: list[str]) -> None:
    """Level/task controls → activity → answer → result, for one skill. Used by skill pages."""
    sup = get_supervisor()
    state = sup.get_state(learner_id())
    my_level = sup.progress.skill_level(state, skill).value
    prefix = f"practice_{skill.value}"
    with st.container(horizontal=True, vertical_alignment="bottom"):
        level = st.selectbox("Level", ["My level"] + list(CEFR_LEVELS), key=f"{prefix}_level",
                             format_func=lambda v: f"My level ({my_level})" if v == "My level" else v,
                             width=180)
        task = st.segmented_control("Task", ["Any"] + tasks, default="Any", key=f"{prefix}_task",
                                    format_func=lambda t: TASK_LABELS.get(t, t))
        fetch = st.button("New exercise", icon=":material/auto_awesome:", type="primary",
                          key=f"{prefix}_new")
    if fetch or f"{prefix}_activity" not in st.session_state:
        if fetch or st.session_state.get(f"{prefix}_autoload", True):
            try:
                output = sup.run_select(
                    learner_id(), skill=skill,
                    level=None if level == "My level" else ProficiencyLevel(level),
                    task=None if task in (None, "Any") else task)
                st.session_state[f"{prefix}_activity"] = output["activity"].activity_id
                st.session_state.pop(f"{prefix}_response", None)
                st.session_state[f"{prefix}_round"] = st.session_state.get(f"{prefix}_round", 0) + 1
            except LookupError as exc:
                st.warning(str(exc), icon=":material/search_off:", title="No exercise found")
                return
    activity = sup.find_activity(st.session_state[f"{prefix}_activity"])
    if activity is None:
        st.session_state.pop(f"{prefix}_activity", None)
        st.rerun()
    response = st.session_state.get(f"{prefix}_response")
    round_key = f"{prefix}_{st.session_state.get(f'{prefix}_round', 0)}"
    main, aside = st.columns([0.68, 0.32], gap="large")
    with main:
        with st.container(border=True):
            show_activity(activity)
            if skill == Skill.reading and activity.task in ("comprehension", "read_sentence"):
                helper = st.expander("Vocabulary help", icon=":material/translate:", on_change="rerun",
                                     key=f"{round_key}_glossary")
                with helper:
                    # Word analysis is only run when the learner opens the panel.
                    glossary = sup.agents[Skill.vocabulary].glossary(
                        activity.content, exclude=[activity.expected_answer, *activity.accepted_answers]
                    ) if helper.open else None
                    if glossary is None:
                        pass
                    elif glossary:
                        st.dataframe([{"word": g["word"], "meaning": g["english"], "type": g["part_of_speech"]}
                                      for g in glossary], hide_index=True, alt="Glossary of words in the text")
                    else:
                        st.caption("No glossary entries for the words in this text yet.")
            if response is None:
                given = answer_controls(activity, round_key)
                if st.button("Check my answer", type="primary", icon=":material/send:",
                             disabled=needs_selection(activity) and not given,
                             key=f"{round_key}_submit", width="stretch"):
                    if not given:
                        st.warning("Write or record your answer first.", icon=":material/edit:")
                    else:
                        outcome = submit_answer(activity, given)
                        if outcome is not None:
                            st.session_state[f"{prefix}_response"] = outcome
                            st.rerun()
        if response is not None:
            show_result(response)
            if st.button("Next exercise", icon=":material/arrow_forward:", type="primary",
                         key=f"{round_key}_next"):
                st.session_state.pop(f"{prefix}_activity", None)
                st.rerun()
    with aside:
        lesson_panel(activity, skill)
        progress_panel(skill)


def lesson_panel(activity: Activity, skill: Skill) -> None:
    if skill not in (Skill.reading, Skill.writing, Skill.grammar):
        return
    with st.container(border=True):
        st.markdown("**Lesson notes**")
        use_ai = st.toggle("Explain with the AI tutor", key=f"lesson_ai_{activity.activity_id}",
                           disabled=not llm_ready(),
                           help="Uses Gemini to add vocabulary and structure notes. Never shows the answer.")
        if st.button("Show notes", key=f"lesson_btn_{activity.activity_id}", icon=":material/school:"):
            with st.spinner("Preparing notes..."):
                lesson = get_supervisor().lesson(activity.activity_id, use_llm=use_ai)
            st.session_state[f"lesson_{activity.activity_id}"] = lesson
        lesson = st.session_state.get(f"lesson_{activity.activity_id}")
        if lesson:
            render_lesson(lesson)


def render_lesson(lesson: dict[str, Any]) -> None:
    for key in ("explanation", "explanation_en", "llm_summary", "structure_notes"):
        if lesson.get(key):
            st.markdown(lesson[key])
    if lesson.get("explanation_ar"):
        arabic(lesson["explanation_ar"], small=True)
    for rule in lesson.get("rules") or []:
        st.markdown(f"- {rule}")
    for item in lesson.get("vocabulary") or []:
        st.markdown(f"- **{item.get('arabic')}** — {item.get('english')}")
    for example in (lesson.get("examples") or []) + (lesson.get("llm_examples") or []):
        if isinstance(example, dict):
            arabic(example.get("arabic", ""), small=True)
            st.caption(example.get("english", ""))
    for question in lesson.get("questions") or []:
        if isinstance(question, dict) and question.get("focus") != "source_question":
            st.markdown(f"- {question.get('question')}")
    for warning in lesson.get("warnings") or []:
        st.caption(warning)
    st.caption("Notes from approved content" if lesson.get("generated_by") in (None, "content", "offline-template")
               else f"AI-generated notes ({lesson.get('generated_by')}), checked so they never reveal the answer")


def progress_panel(skill: Skill) -> None:
    sup = get_supervisor()
    summary = sup.summary(learner_id())
    with st.container(border=True):
        st.markdown(f"**Your {SKILL_META[skill.value]['label'].lower()}**")
        st.metric("Level", summary["skill_levels"][skill.value],
                  help="From your placement test, or estimated from practice.")
        st.progress(summary["mastery"][skill.value], text=f"Mastery {round(summary['mastery'][skill.value] * 100)}%")
        done = summary["approved_attempts_by_skill"][skill.value]
        accuracy = summary["accuracy_by_skill"][skill.value]
        st.caption(f"{done} completed" + (f" · {round(accuracy * 100)}% correct" if accuracy is not None else ""))


def public_activity(activity: Activity) -> dict[str, Any]:
    return activity.model_dump(exclude=HIDDEN_ACTIVITY_FIELDS)


def content_stats() -> dict[str, Any]:
    return get_content_store().stats()


@st.cache_data(ttl=60, show_spinner=False)
def speech_ready() -> tuple[bool, str]:
    """Cached for a minute: the check imports faster-whisper and scans the model cache."""
    status = stt_status()
    return bool(status.get("available")), status.get("detail", "")
