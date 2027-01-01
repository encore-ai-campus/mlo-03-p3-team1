# 서비스별 앱과 통합 앱(app.main)이 정해진 API만 갖는지 검사합니다.
import warnings
from importlib import import_module

import pytest
from fastapi.testclient import TestClient

from app.main import app

# 폴더 분리 전(a0c7e57) API 목록을 설계 문서의 담당 서비스별로 적은 기준값입니다. 라우터에서 만들지 않습니다.
# API를 추가·변경·삭제하거나 담당 서비스를 바꿀 때 함께 고칩니다.
EXPECTED = {
    "user": """
        POST /api/v1/admin/auth/login
        POST /api/v1/admin/auth/logout
        GET /api/v1/admin/auth/session
        POST /api/v1/user/auth/login
        POST /api/v1/user/auth/logout
        POST /api/v1/user/auth/password
        POST /api/v1/user/auth/preferences
        POST /api/v1/user/auth/behavior
        GET /api/v1/user/auth/delivery-addresses
        POST /api/v1/user/auth/profile
        GET /api/v1/user/auth/session
        POST /api/v1/user/auth/signup
        POST /api/v1/user/auth/withdraw
    """,
    "product": """
        GET /api/v1/admin/inquiries
        GET /api/v1/admin/inquiries/{inquiry_id}
        POST /api/v1/admin/inquiries/{inquiry_id}/answer
        POST /api/v1/admin/products
        GET /api/v1/admin/products/options
        POST /api/v1/admin/products/{product_id}/publish
        POST /api/v1/user/auth/inquiry
        POST /api/v1/user/auth/review
        GET /api/v1/user/products
        GET /api/v1/user/products/{pid}/questions
        GET /api/v1/user/products/{pid}/reviews
        GET /api/v1/user/products/{pid}/stats
    """,
    "search": """
        GET /api/v1/user/search/faq
        GET /api/v1/user/search/products
        GET /api/v1/user/search/storefront/products
        GET /api/v1/user/search/stores
    """,
    "order": """
        GET /api/v1/admin/orders
        POST /api/v1/admin/orders/{order_id}/claim
        POST /api/v1/admin/orders/{order_id}/stage
        POST /api/v1/user/auth/checkout
        POST /api/v1/user/auth/claim
        POST /api/v1/user/auth/direct-checkout
        GET /api/v1/user/auth/orders/search
    """,
    "inventory": """
        POST /api/v1/admin/inventory/adjustments
        POST /api/v1/admin/inventory/lot-operations
        GET /api/v1/admin/inventory/integrated-stock/warehouses/{warehouse_id}
        GET /api/v1/admin/inventory/integrated-stock/products/{product_id}
        GET /api/v1/admin/inventory/movements
        POST /api/v1/admin/inventory/receipts
        GET /api/v1/admin/inventory/store-scenes
        POST /api/v1/admin/inventory/store-scenes/simulation/all
        POST /api/v1/admin/inventory/store-scenes/visitors/all
        POST /api/v1/admin/inventory/store-scenes/visitors/random
        POST /api/v1/admin/inventory/store-scenes/{store_code}
        POST /api/v1/admin/inventory/store-scenes/{store_code}/simulation
        POST /api/v1/admin/inventory/transfers
        GET /api/v1/admin/logistics-network/facilities
        GET /api/v1/admin/logistics-network/facilities/{facility_id}
        GET /api/v1/admin/logistics-network/facilities/{facility_id}/summary
        GET /api/v1/admin/logistics-network/overview
        GET /api/v1/admin/logistics-network/routes
        GET /api/v1/admin/logistics-network/vehicles
        GET /api/v1/admin/shipments
        POST /api/v1/admin/shipments/claim
        GET /api/v1/admin/shipments/settings
        PUT /api/v1/admin/shipments/settings
        POST /api/v1/admin/shipments/{shipment_id}/events
        GET /api/v1/admin/warehouses/inventory
        GET /api/v1/admin/warehouses/locations
        GET /api/v1/admin/warehouses/products
        GET /api/v1/admin/warehouses/products/totals
        GET /api/v1/admin/warehouses/products/{product_id}
        GET /api/v1/admin/warehouses/{warehouse_id}/stock
        GET /api/v1/user/products/stock
        GET /api/v1/user/store-stock/products/{product_id}
        GET /api/v1/user/store-stock/stores
        GET /api/v1/user/store-stock/stores/{store_code}
        GET /api/v1/user/store-stock/stores/{store_code}/scene
    """,
    "analytics": """
        GET /api/v1/admin/analytics/anomalies
        GET /api/v1/admin/analytics/delivery-delays
        GET /api/v1/admin/analytics/demand-forecast
        GET /api/v1/admin/analytics/facility-comparison
        GET /api/v1/admin/analytics/facility-productivity
        GET /api/v1/admin/analytics/replenishment-efficiency
        GET /api/v1/admin/analytics/summary
    """,
}


def expected(name) -> set[str]:
    return {line.strip() for line in EXPECTED[name].strip().splitlines()}


def operations(target) -> set[str]:
    return {f"{method.upper()} {path}" for path, methods in target.openapi()["paths"].items() for method in methods}


@pytest.mark.parametrize("name", EXPECTED)
def test_service_app_has_only_its_apis(name):
    service = import_module(f"services.{name}.main").app
    assert operations(service) == expected(name) | {"GET /health"}
    assert TestClient(service).get("/health").json() == {"status": "ok", "revision": None}


def test_combined_app_has_every_api_once():
    names = [api for name in EXPECTED for api in expected(name)]
    assert len(names) == len(set(names)) == 78
    assert operations(app) == set(names) | {"GET /health"}


@pytest.mark.parametrize("module", ["app.main", *(f"services.{name}.main" for name in EXPECTED)])
def test_no_api_is_registered_twice(module, monkeypatch):
    # 같은 API를 두 번 등록해도 OpenAPI에서는 하나로 합쳐지므로, 명세를 새로 만들 때 나오는 중복 경고로 확인한다.
    target = import_module(module).app
    monkeypatch.setattr(target, "openapi_schema", None)
    with warnings.catch_warnings():
        warnings.filterwarnings("error", message="Duplicate Operation ID")
        target.openapi()
