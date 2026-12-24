# 검색 테스트는 통합 앱이 아니라 검색 서비스 단독 앱으로 실행합니다. 통합 앱의 API 목록은 tests/test_service_apps.py에서 검사합니다.
import pytest

from services.search.main import app


@pytest.fixture
def target_app():
    return app
