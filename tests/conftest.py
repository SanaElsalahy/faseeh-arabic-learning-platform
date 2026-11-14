import pytest
from fastapi.testclient import TestClient

import app.integrations.gemini_client as gemini_client
from app.agents.supervisor import Supervisor
from app.integrations.llm import MockLLM, set_llm
from app.main import app
from app.speech.stt import set_stt


@pytest.fixture(autouse=True)
def offline_services(monkeypatch, tmp_path):
    """No test reaches Gemini, OpenAI or a Whisper model: keys removed, services reset.

    The learner database points at a temporary file so tests never touch var/.
    """
    monkeypatch.setenv("LEARNER_DB_PATH", str(tmp_path / "learners.sqlite3"))
    for name in ("GEMINI_API_KEY", "OPENAI_API_KEY", "GEMINI_MODEL", "DEFAULT_MODEL", "LLM_PROVIDER"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("SPEECH_TO_TEXT_PROVIDER", "mock")
    monkeypatch.setattr(gemini_client, "load_dotenv", lambda *a, **k: False)
    monkeypatch.setattr(gemini_client, "_sleep", lambda seconds: None)  # no real backoff waits
    gemini_client.reset_gemini_client()
    set_llm(None)
    set_stt(None)
    yield
    set_llm(None)
    set_stt(None)
    gemini_client.reset_gemini_client()


@pytest.fixture
def client(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "supervisor", Supervisor())
    return TestClient(app)


def rubric_lines(prompt: str) -> list[str]:
    """Criteria exactly as evaluate_with_rubric lists them."""
    lines = prompt.splitlines()
    start = next(i for i, line in enumerate(lines) if line.startswith("Rubric criteria"))
    out = []
    for line in lines[start + 1:]:
        if not line.startswith("- "):
            break
        out.append(line[2:])
    return out


def make_rubric_mock(score: float = 0.8, task_completed: bool = True, corrections=None,
                     feedback: str = "Good work. Keep going.", second_overall: float | None = None):
    """MockLLM answering rubric evaluations consistently with the prompt's criteria."""
    def responder(prompt: str) -> dict:
        return {"scores": [{"criterion": c, "score": score, "comment": "ok"} for c in rubric_lines(prompt)],
                "overall": score, "task_completed": task_completed, "corrections": corrections or [],
                "strengths": ["clear sentences"], "feedback": feedback}
    return MockLLM({"RubricEvaluation": responder,
                    "SecondOpinion": {"overall": second_overall if second_overall is not None else score,
                                      "task_completed": task_completed, "concerns": []}})


@pytest.fixture
def rubric_llm():
    return make_rubric_mock()
