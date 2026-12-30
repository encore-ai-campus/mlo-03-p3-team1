# 출고 작업 조회·맡기·상태 변경과 스위치 API를 실제 SQL(SQLite)로 검사합니다.
from collections import namedtuple
from datetime import datetime, timedelta

import pytest
from sqlalchemy import text

from common import admin_session
from common.core import permissions
from common.database.dependencies import get_db_engine
from common.shipment import settings, workflow

pytestmark = pytest.mark.filterwarnings("ignore:The default datetime adapter")
URL = "/api/v1/admin/shipments"
HEADERS = {"X-Omni-Request": "1"}
START = datetime(2026, 12, 30, 3, 0, 0, 1)
Admin = namedtuple("Admin", "admin_id name")


@pytest.fixture
def api(client, target_app, shipment_db, monkeypatch):
    target_app.dependency_overrides[get_db_engine] = lambda: shipment_db
    find = lambda engine, token: Admin(3, "담당자") if token == "good" else None  # noqa: E731
    monkeypatch.setattr(permissions, "find_admin", find)
    monkeypatch.setattr(admin_session, "find_admin", find)
    client.cookies.set(admin_session.ADMIN_COOKIE, "good")
    at(monkeypatch, 0)
    with shipment_db.begin() as c:
        c.execute(text("INSERT INTO inventory_lots VALUES (4012,'L-4012','2026-12-01')"))
        c.execute(text("INSERT INTO stock_movements VALUES (1,'DC-1',906,-2,'주문 출고',7)"))
        c.execute(text("INSERT INTO stock_lot_movements VALUES (1,906,4012,-2)"))
        workflow.create(c, 7, "DC-1", {906: 2})
        workflow.create(c, 8, "MFC-1", {12: 1})
    return client


def at(monkeypatch, minutes):
    monkeypatch.setattr(workflow, "utc_now", lambda: START + timedelta(minutes=minutes))


def send(api, event_type, shipment_id=1):
    return api.post(f"{URL}/{shipment_id}/events", json={"event_type": event_type}, headers=HEADERS)


def code(response):
    return response.status_code, response.json()["error"]["code"]


def test_list_shows_lots_and_filters(api):
    rows = api.get(URL).json()["data"]
    assert [(row["shipment_id"], row["warehouse_name"], row["status"]) for row in rows] == [
        (1, "이천", "REQUESTED"), (2, "강남", "REQUESTED")]
    assert rows[0]["items"] == [{"product_id": 906, "product_name": "토너", "quantity": 2, "lot_id": 4012,
                                 "lot_code": "L-4012", "expires_on": "2026-12-01"}]
    assert rows[1]["items"][0]["lot_id"] is None
    assert [r["shipment_id"] for r in api.get(URL, params={"warehouse_id": "MFC-1"}).json()["data"]] == [2]
    assert api.get(URL, params={"status": "SHIPPED"}).json()["data"] == []
    assert api.get(URL, params={"status": "WRONG"}).status_code == 422
    assert [r["shipment_id"] for r in api.get(URL, params={"limit": 1, "offset": 1}).json()["data"]] == [2]


def test_times_are_sent_as_utc(api):
    assert api.get(URL).json()["data"][0]["created_at"].endswith(("Z", "+00:00"))


def test_admin_claims_and_finishes_shipping(api, monkeypatch, shipment_db):
    body = {"warehouse_id": "DC-1"}
    assert api.post(f"{URL}/claim", json=body, headers=HEADERS).json()["data"] is None
    at(monkeypatch, 10)
    claimed = api.post(f"{URL}/claim", json=body, headers=HEADERS).json()["data"]
    assert claimed["shipment_id"] == 1 and claimed["claimed_by"] == 3 and claimed["items"]
    for event, status in (("PICKING_STARTED", "PICKING"), ("PICKING_COMPLETED", "PICKED"), ("PACKING_STARTED", "PACKING"),
                          ("PACKING_COMPLETED", "PACKED"), ("SHIPPING_COMPLETED", "SHIPPED")):
        data = send(api, event).json()["data"]
        assert (data["status"], data["changed"]) == (status, True)
    again = send(api, "SHIPPING_COMPLETED").json()["data"]
    assert (again["status"], again["changed"]) == ("SHIPPED", False)
    with shipment_db.connect() as c:
        body = c.execute(text("SELECT payload FROM logistics_outbox WHERE type='PACKING_STARTED'")).scalar()
    assert '"worker_id": "ADMIN-3"' in body and '"available_workers": 3' in body


def test_event_errors(api, monkeypatch):
    at(monkeypatch, 10)
    assert code(send(api, "PICKING_STARTED")) == (409, "SHIPMENT_NOT_CLAIMED")
    assert code(send(api, "PICKING_STARTED", 99)) == (404, "SHIPMENT_NOT_FOUND")
    api.post(f"{URL}/claim", json={"warehouse_id": "DC-1"}, headers=HEADERS)
    assert code(send(api, "PACKING_STARTED")) == (409, "SHIPMENT_STEP_INVALID")
    assert send(api, "DELIVERY_COMPLETED").status_code == 422   # 배송 완료는 자동 작업자만 한다


def test_switch_can_be_turned_on_only_while_worker_runs(api, shipment_db):
    off = api.get(f"{URL}/settings").json()["data"]
    assert (off["enabled"], off["worker_running"], off["updated_by"]) == (False, False, None)
    assert code(api.put(f"{URL}/settings", json={"enabled": True}, headers=HEADERS)) == (409, "SHIPMENT_WORKER_STOPPED")
    with shipment_db.begin() as c:
        settings.mark_worker(c, workflow.utc_now())
    on = api.put(f"{URL}/settings", json={"enabled": True}, headers=HEADERS).json()["data"]
    assert (on["enabled"], on["worker_running"], on["updated_by"]) == (True, True, "담당자")
    assert on["minutes"]["wait"] == 10


def test_switch_can_be_turned_off_while_worker_is_stopped(api, shipment_db):
    with shipment_db.begin() as c:
        settings.save(c, settings.FLOW_ENABLED, "true", 3)
    assert api.put(f"{URL}/settings", json={"enabled": False}, headers=HEADERS).json()["data"]["enabled"] is False


CHANGES = [("post", "/claim", {"warehouse_id": "DC-1"}), ("post", "/1/events", {"event_type": "PICKING_STARTED"}),
           ("put", "/settings", {"enabled": False})]


@pytest.mark.parametrize("method, path, body", [("get", "", None), ("get", "/settings", None), *CHANGES])
def test_login_is_required(api, method, path, body):
    api.cookies.clear()
    assert api.request(method, URL + path, json=body, headers=HEADERS).status_code == 401


@pytest.mark.parametrize("method, path, body", CHANGES)
def test_changes_need_a_logged_in_admin_not_a_shared_token(api, monkeypatch, method, path, body):
    # 누가 작업했는지 남겨야 하므로 공용 토큰으로는 바꿀 수 없다.
    api.cookies.clear()
    monkeypatch.setattr(permissions, "_has_admin_token", lambda request: True)
    assert api.get(URL).status_code == 200
    assert api.request(method, URL + path, json=body, headers=HEADERS).status_code == 401
