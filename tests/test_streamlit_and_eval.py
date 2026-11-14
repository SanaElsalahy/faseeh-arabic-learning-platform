"""Streamlit dashboard start-up (AppTest) and the evaluation framework."""

import pytest

from app.evaluation import runner
from app.evaluation.cases import NORMALIZATION_CASES, ROUTING_CASES, build_assessment_cases, build_leak_cases


def test_evaluation_cases_cover_every_skill_and_level():
    cases = build_assessment_cases(per_level=1)
    skills = {c.skill for c in cases}
    assert skills == {"reading", "writing", "listening", "speaking", "vocabulary", "grammar"}
    assert {c.level for c in cases} == {"A1", "A2", "B1", "B2", "C1", "C2"}
    assert {c.kind for c in cases} >= {"correct", "wrong", "empty"}
    assert len(build_leak_cases()) > 500 and len(ROUTING_CASES) >= 15 and len(NORMALIZATION_CASES) >= 10


def test_offline_benchmark_runs_and_reports(tmp_path):
    report = runner.run("offline", per_level=1)
    sections = report.sections
    assert sections["normalization"]["accuracy"] == 1.0
    assert sections["routing"]["skill_accuracy"] == 1.0
    assert sections["assessment"]["mastery_policy_violations"] == 0
    assert sections["answer_leaks"]["leaks"] == 0
    assert sections["critic_logic"]["passed"] == sections["critic_logic"]["total"]
    assert sections["graph_revision_loop"]["passed"] is True
    assert all(row["verdict_accuracy"] == 1.0 for row in sections["assessment"]["per_skill"].values()), \
        [f for f in report.failures if f.section == "assessment"]
    runner.save(report, tmp_path / "r.json", tmp_path / "r.md")
    text = (tmp_path / "r.md").read_text(encoding="utf-8")
    assert "Keyed assessment" in text and "## Failures" in text
    assert (tmp_path / "r.json").stat().st_size > 1000


def test_live_sections_skip_without_services():
    from app.agents.supervisor import Supervisor
    report = runner.Report(generated_at="now", mode="live", content={"total_records": 0, "per_skill": {}})
    runner.eval_live_llm(report, Supervisor())
    assert report.sections["live_llm"]["skipped"] is True
    runner.eval_live_whisper(report)
    assert "live_whisper" in report.sections  # ran or skipped, never fabricated


def test_streamlit_app_starts_and_every_page_renders():
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    script = Path(__file__).resolve().parents[1] / "app" / "demo" / "streamlit_app.py"
    app = AppTest.from_file(str(script), default_timeout=180)
    app.run()
    assert not app.exception
    labels = [m.label for m in app.metric]
    assert "Estimated level" in labels and "Placement test" in labels
    for page in ("placement", "reading", "writing", "listening", "speaking", "vocab_grammar",
                 "progress", "dev_multi_agent", "dev_datasets", "dev_benchmark", "dev_health"):
        app.switch_page(f"app_pages/{page}.py").run()
        assert not app.exception, (page, [e.value for e in app.exception])


def test_streamlit_reading_practice_round_trip():
    from pathlib import Path

    from streamlit.testing.v1 import AppTest

    script = Path(__file__).resolve().parents[1] / "app" / "demo" / "streamlit_app.py"
    app = AppTest.from_file(str(script), default_timeout=180)
    app.run()
    app.switch_page("app_pages/reading.py").run()
    app.segmented_control(key="practice_reading_task").set_value("read_sentence").run()
    app.button(key="practice_reading_new").click().run()
    assert not app.exception
    radio = next(r for r in app.radio if r.key and r.key.endswith("_choice"))
    radio.set_value(radio.options[0]).run()
    submit = next(b for b in app.button if b.key and b.key.endswith("_submit"))
    submit.click().run()
    assert not app.exception
    # A result panel is shown: either the success or the not-quite alert.
    assert app.success or app.error
