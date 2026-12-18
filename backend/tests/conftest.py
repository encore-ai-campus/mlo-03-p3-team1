# 테스트에서 공통으로 사용할 설정과 픽스처를 정의합니다.
from contextlib import contextmanager

import pytest
from fastapi.testclient import TestClient

from app.main import app


class FakeEngine:
    # 실제 DB 없이 서비스의 engine.begin() 호출을 대신한다. Repository는 테스트에서 monkeypatch로 교체한다.
    @contextmanager
    def begin(self):
        yield object()


@pytest.fixture
def fake_engine() -> FakeEngine:
    return FakeEngine()


@pytest.fixture
def client():
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
