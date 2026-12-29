from fastapi.testclient import TestClient

from app import app


def test_health_endpoint():
    response = TestClient(app).get("/healthz")
    assert response.status_code == 200
    assert response.json()["ok"] is True


def test_webhook_rejects_invalid_secret(monkeypatch):
    monkeypatch.setenv("TELEGRAM_WEBHOOK_SECRET", "test_secret_123")
    response = TestClient(app).post("/api/webhook", json={})
    assert response.status_code == 403


def test_webhook_requires_secret_configuration(monkeypatch):
    monkeypatch.delenv("TELEGRAM_WEBHOOK_SECRET", raising=False)
    response = TestClient(app).post("/api/webhook", json={})
    assert response.status_code == 503

from storage import claim_update, release_update


def test_webhook_update_deduplication(tmp_path):
    db = str(tmp_path / "updates.sqlite3")
    assert claim_update(db, 12345) is True
    assert claim_update(db, 12345) is False
    release_update(db, 12345)
    assert claim_update(db, 12345) is True
