from fastapi.testclient import TestClient

from src.main import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json() == {"status": "ok"}


def test_trends():
    r = client.get("/api/trends")
    assert r.status_code == 200
    assert r.json() == []
