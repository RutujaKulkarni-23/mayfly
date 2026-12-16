from types import SimpleNamespace

from fastapi.testclient import TestClient

from app.main import app


def test_healthz_does_not_touch_db(monkeypatch) -> None:
    """TC-A1: /healthz returns 200 even if the database check fails."""
    monkeypatch.setattr("app.main.check_db", lambda: False)
    with TestClient(app) as client:
        resp = client.get("/healthz")
    assert resp.status_code == 200
    assert resp.json() == {"status": "ok"}


def test_readyz_reflects_db_status(monkeypatch) -> None:
    """TC-B1 & TC-B2: /readyz returns 200 when DB is up and 503 when unreachable."""
    with TestClient(app) as client:
        monkeypatch.setattr("app.main.check_db", lambda: True)
        up = client.get("/readyz")
        assert up.status_code == 200
        assert up.json() == {"status": "ready", "database": "ok"}

        monkeypatch.setattr("app.main.check_db", lambda: False)
        down = client.get("/readyz")
        assert down.status_code == 503
        assert down.json() == {"status": "not_ready", "database": "unreachable"}


def test_meta_reflects_injected_settings(monkeypatch) -> None:
    """TC-A8: /api/meta returns environment, pr_number, and commit_sha."""
    fake = SimpleNamespace(app_env="preview", pr_number=42, commit_sha="abc1234")
    monkeypatch.setattr("app.routers.meta.settings", fake)
    with TestClient(app) as client:
        resp = client.get("/api/meta")
    assert resp.status_code == 200
    assert resp.json() == {
        "app": "mayfly-api",
        "environment": "preview",
        "pr_number": 42,
        "commit_sha": "abc1234",
        "image_tag": "abc1234",
    }
