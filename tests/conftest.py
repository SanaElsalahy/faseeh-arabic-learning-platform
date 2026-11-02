import pytest
from fastapi.testclient import TestClient

from app.agents.supervisor import Supervisor
from app.main import app


@pytest.fixture
def client(monkeypatch):
    import app.main as main
    monkeypatch.setattr(main, "supervisor", Supervisor())
    return TestClient(app)
