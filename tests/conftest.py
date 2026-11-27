import os
import tempfile

# Point the learner database at a throw-away file BEFORE app.main is imported: importing it builds
# the Supervisor (and runs migrations) immediately, so the real var/faseeh_learners.sqlite3 must
# never be opened by the test suite.
os.environ["LEARNER_DB_PATH"] = os.path.join(tempfile.mkdtemp(prefix="faseeh-tests-"), "import.sqlite3")
os.environ["PRONUNCIATION_ENABLED"] = "false"  # tests never load the 1.3 GB phoneme model (see test_pronunciation.py)

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

import app.integrations.gemini_client as gemini_client  # noqa: E402
from app.agents.supervisor import Supervisor  # noqa: E402
from app.auth import deps  # noqa: E402
from app.auth.deps import Principal  # noqa: E402
from app.integrations.llm import MockLLM, set_llm  # noqa: E402
from app.main import app  # noqa: E402
from app.speech.stt import set_stt  # noqa: E402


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


def _test_principal(learner_id: str = "test-learner", kind: str = "learner") -> Principal:
    return Principal(user_id=0, username="tester", display_name="tester", role=kind, learner_id=learner_id,
                     kind=kind, session_id="test")


@pytest.fixture
def client(monkeypatch):
    """Functional API client for the learning features (agents, Critic, progress, placement).

    Authentication is satisfied by dependency overrides so these tests can keep addressing learners
    by name, exactly as before Stage 2. The overrides only replace *who the caller is*; the CSRF
    guard still runs (the client sends the required header, as the React app does). Authentication,
    ownership and developer access are tested without any override in tests/test_auth*.py.
    """
    import app.main as main
    monkeypatch.setattr(main, "supervisor", Supervisor())

    def placement_owner(session_id: str) -> Principal:
        try:
            return _test_principal(main.supervisor.placement.get(session_id).learner_id)
        except KeyError:  # unknown session: let the endpoint answer 404 as it always has
            return _test_principal()

    app.dependency_overrides[deps.learner_access] = lambda learner_id: _test_principal(learner_id)
    app.dependency_overrides[deps.placement_access] = placement_owner
    app.dependency_overrides[deps.require_user] = lambda: _test_principal()
    app.dependency_overrides[deps.require_developer] = lambda: _test_principal(kind="developer")
    yield TestClient(app, headers={"X-Faseeh-Request": "1"})
    app.dependency_overrides.clear()


@pytest.fixture
def auth_repo(tmp_path):
    """A real file-backed repository for account / security tests."""
    from app.database.repository import SqliteLearnerRepository
    repo = SqliteLearnerRepository(tmp_path / "auth.sqlite3")
    yield repo
    repo.close()


@pytest.fixture
def auth_client(monkeypatch, auth_repo):
    """API client with NO authentication overrides, backed by a real SQLite repository."""
    import app.main as main
    monkeypatch.setattr(main, "supervisor", Supervisor(repository=auth_repo))
    app.dependency_overrides.clear()
    return TestClient(app, base_url="http://localhost", headers={"X-Faseeh-Request": "1"})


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
