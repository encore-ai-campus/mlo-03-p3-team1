# 서비스별 앱이 자기 API만 갖고, 모두 합치면 통합 앱(app.main)과 같은지 검사합니다.
from importlib import import_module

import pytest
from fastapi.testclient import TestClient

from app.main import app

COUNTS = {"user": 8, "product": 12, "search": 4, "order": 7, "inventory": 19, "analytics": 7}


def operations(target) -> set[tuple[str, str]]:
    return {(method, path) for path, methods in target.openapi()["paths"].items()
            for method in methods if path != "/health"}


@pytest.mark.parametrize("name, count", COUNTS.items())
def test_service_app_has_only_its_apis(name, count):
    service = import_module(f"services.{name}.main").app
    assert len(operations(service)) == count
    assert TestClient(service).get("/health").json() == {"status": "ok"}


def test_combined_app_is_the_sum_of_services():
    parts = [operations(import_module(f"services.{name}.main").app) for name in COUNTS]
    assert sum(map(len, parts)) == len(set().union(*parts)) == 57
    assert set().union(*parts) == operations(app)
