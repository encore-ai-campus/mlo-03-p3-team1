# GET /health의 상태 코드와 응답 본문을 검증합니다.
from fastapi.testclient import TestClient

from app.main import app
from common import health


def test_health_returns_running_revision(monkeypatch):
    monkeypatch.setattr(health, "REVISION", "abc1234")
    response = TestClient(app).get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "revision": "abc1234"}


def test_revision_is_read_from_release_folder(monkeypatch, tmp_path):
    (tmp_path / "common").mkdir()
    monkeypatch.setattr(health, "__file__", str(tmp_path / "common" / "health.py"))
    assert health.read_revision() is None
    (tmp_path / "REVISION").write_text("abc1234\n", encoding="utf-8")
    assert health.read_revision() == "abc1234"
