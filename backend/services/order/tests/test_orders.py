# 전체 주문 조회 및 상태 관리 API를 검증합니다.
from datetime import datetime
from unittest.mock import MagicMock

import pytest
from sqlalchemy import create_engine

from app.main import app
from common import order_progress
from common.core.config import get_settings
from common.shipment import workflow
from services.order.api.admin import get_order_service
from services.order.repositories import order_repository as repository
from services.order.schemas.admin import AdminOrderResponse
from services.order.services.order_service import AdminOrderService

BASE_URL = "/api/v1/admin/orders"
TOKEN = "test-admin-token"
HEADERS = {"X-Admin-Token": TOKEN}

ORDER_ROW = {
    "order_id": 7, "user_id": 3, "email": "a@example.com", "created_at": datetime(2026, 12, 21, 10),
    "stage": 1, "amount": 33000, "recipient": "홍길동", "item_count": 2, "claim_type": None,
}


@pytest.fixture
def admin_env(monkeypatch, fake_engine):
    monkeypatch.setenv("ADMIN_API_TOKEN", TOKEN)
    monkeypatch.setenv("ORDER_STAGE_INTERVAL_SECONDS", "600")
    get_settings.cache_clear()
    app.dependency_overrides[get_order_service] = lambda: AdminOrderService(fake_engine)
    progressed = []
    monkeypatch.setattr(order_progress, "progress_by_elapsed_time",
                        lambda conn, interval, user_id=None: progressed.append(interval))
    yield progressed
    get_settings.cache_clear()


def fake_state(monkeypatch, state, advanced=1):
    calls = []
    if state is not None:
        state = {"has_shipment": 0, **state}
    monkeypatch.setattr(repository, "find_order_state", lambda conn, oid: state)
    monkeypatch.setattr(repository, "advance_one_stage",
                        lambda conn, oid, expected: calls.append((oid, expected)) or advanced)
    return calls


def test_rejects_when_token_not_configured(client, monkeypatch):
    monkeypatch.delenv("ADMIN_API_TOKEN", raising=False)
    get_settings.cache_clear()
    try:
        response = client.get(BASE_URL, headers=HEADERS)
    finally:
        get_settings.cache_clear()
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"


def test_rejects_wrong_or_missing_token(client, admin_env):
    assert client.get(BASE_URL).status_code == 401
    response = client.post(f"{BASE_URL}/7/stage", headers={"X-Admin-Token": "wrong"},
                           json={"expected_stage": 0})
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "ADMIN_UNAUTHORIZED"


def test_list_orders_applies_elapsed_progress_first(client, admin_env, monkeypatch):
    received = {}
    monkeypatch.setattr(repository, "find_orders",
                        lambda conn, **kwargs: received.update(kwargs) or [ORDER_ROW])
    response = client.get(BASE_URL, params={"stage": 1, "limit": 20}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["data"][0]["order_id"] == 7
    assert received == {"stage": 1, "limit": 20, "offset": 0, "claim_status": None}
    assert admin_env == [600]


def test_list_orders_filters_by_claim_status(client, admin_env, monkeypatch):
    received = {}
    row = {**ORDER_ROW, "stage": 3, "claim_type": "반품", "claim_status": "신청"}
    monkeypatch.setattr(repository, "find_orders",
                        lambda conn, **kwargs: received.update(kwargs) or [row])
    response = client.get(BASE_URL, params={"claim_status": "신청"}, headers=HEADERS)
    assert response.status_code == 200
    assert response.json()["data"][0]["claim_status"] == "신청"
    assert received["claim_status"] == "신청"
    assert client.get(BASE_URL, params={"claim_status": "대기"}, headers=HEADERS).status_code == 422


def test_list_orders_shows_shipment_status_only_for_orders_with_shipment(client, admin_env, monkeypatch, tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'orders.db'}")
    with engine.begin() as db:
        for sql in (
            "CREATE TABLE users (user_id, email)", "INSERT INTO users VALUES (1,'a@example.com')",
            "CREATE TABLE orders (order_id, user_id, created_at, stage, amount, recipient)",
            "INSERT INTO orders VALUES (7,1,'2026-12-30',1,1000,'가'),(8,1,'2026-12-30',1,2000,'나')",
            "CREATE TABLE order_items (user_id, order_id, quantity)", "CREATE TABLE order_claims (user_id, order_id, claim_type, status)",
            "CREATE TABLE stock_movements (movement_id, warehouse_id, order_id, reason, quantity)",
            "CREATE TABLE warehouse (warehouse_id, name)",
            "CREATE TABLE shipments (order_id, status)", "INSERT INTO shipments VALUES (8,'PICKING')",
        ):
            db.exec_driver_sql(sql)
        rows = repository.find_orders(db)
    monkeypatch.setattr(repository, "find_orders", lambda conn, **kwargs: rows)
    data = client.get(BASE_URL, headers=HEADERS).json()["data"]
    assert [(row["order_id"], row["shipment_status"]) for row in data] == [(8, "PICKING"), (7, None)]


def test_shipment_status_accepts_every_workflow_status():
    for status in [*workflow.FLOW, workflow.CANCELED]:
        assert AdminOrderResponse(**{**ORDER_ROW, "shipment_status": status}).shipment_status == status


@pytest.fixture
def orders_db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'order_pages.db'}")
    with engine.begin() as db:
        for sql in (
            "CREATE TABLE users (user_id, email)", "INSERT INTO users VALUES (1,'a@example.com'),(2,'b@example.com')",
            "CREATE TABLE orders (order_id, user_id, created_at, stage, amount, recipient)",
            """INSERT INTO orders VALUES (1,2,'2026-12-30',3,1000,'가'),(2,1,'2026-12-30',0,1000,'나'),
               (3,2,'2026-12-30',3,1000,'다'),(4,1,'2026-12-30',3,1000,'라'),(5,2,'2026-12-30',0,1000,'마')""",
            "CREATE TABLE order_items (user_id, order_id, quantity)", "INSERT INTO order_items VALUES (1,4,2),(1,4,3),(2,5,1)",
            "CREATE TABLE order_claims (user_id, order_id, claim_type, status)",
            "INSERT INTO order_claims VALUES (2,1,'반품','신청'),(1,2,'취소','완료'),(1,4,'교환','신청')",
            "CREATE TABLE stock_movements (movement_id, warehouse_id, order_id, reason, quantity)",
            "INSERT INTO stock_movements VALUES (1,'DC-01',4,'주문 출고',-2),(2,'DC-02',4,'주문 출고',-3)",
            "CREATE TABLE warehouse (warehouse_id, name)", "INSERT INTO warehouse VALUES ('DC-01','중앙'),('DC-02','남부')",
            "CREATE TABLE shipments (order_id, status)",
        ):
            db.exec_driver_sql(sql)
        yield db


@pytest.mark.parametrize("filters, expected", [
    ({"limit": 2}, [5, 4]),
    ({"limit": 2, "offset": 2}, [3, 2]),
    ({"stage": 3, "limit": 2}, [4, 3]),
    ({"claim_status": "신청"}, [4, 1]),
    ({"claim_status": "신청", "limit": 1, "offset": 1}, [1]),
    ({"stage": 0, "claim_status": "완료"}, [2]),
    ({"stage": 0, "claim_status": "신청"}, []),
])
def test_find_orders_filters_and_pages_newest_first(orders_db, filters, expected):
    assert [row["order_id"] for row in repository.find_orders(orders_db, **filters)] == expected


def test_find_orders_keeps_joined_details(orders_db):
    row = repository.find_orders(orders_db, limit=1, offset=1)[0]
    assert (row["order_id"], row["email"], row["item_count"]) == (4, "a@example.com", 5)
    assert (row["fulfillment_center_id"], row["fulfillment_center_name"]) == ("DC-01", "중앙")
    assert (row["claim_type"], row["claim_status"], row["shipment_status"]) == ("교환", "신청", None)


@pytest.mark.parametrize("filters", [{}, {"stage": 3}, {"claim_status": "신청"}])
def test_find_orders_picks_page_before_joining_details(filters):
    # 전체 주문을 회원·재고 이력과 연결한 뒤 정렬하면 주문이 많을 때 몇 초가 걸린다.
    db = MagicMock()
    repository.find_orders(db, **filters)
    sql = str(db.execute.call_args.args[0])
    assert sql.index("LIMIT :limit") < sql.index("JOIN users")


def fake_claim(monkeypatch, claim, resolved=1):
    calls = []
    monkeypatch.setattr(repository, "find_claim", lambda conn, oid: claim)
    monkeypatch.setattr(repository, "resolve_claim",
                        lambda conn, oid, status: calls.append(("resolve", oid, status)) or resolved)
    monkeypatch.setattr(repository, "restore_stock",
                        lambda conn, oid, reason: calls.append(("restock", oid, reason)))
    monkeypatch.setattr(repository, "refund_payment", lambda conn, oid: calls.append(("refund", oid)))
    return calls


def test_return_completion_restocks_and_refunds(client, admin_env, monkeypatch):
    calls = fake_claim(monkeypatch, {"claim_type": "반품", "status": "신청"})
    response = client.post(f"{BASE_URL}/7/claim", headers=HEADERS, json={"decision": "완료"})
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "claim_type": "반품", "claim_status": "완료"}
    assert response.json()["message"] == "반품 신청을 완료 처리했습니다."
    assert calls == [("resolve", 7, "완료"), ("restock", 7, "반품 복구"), ("refund", 7)]


@pytest.mark.parametrize("kind, decision", [("반품", "거절"), ("교환", "완료"), ("교환", "거절")])
def test_other_resolutions_do_not_touch_stock_or_payment(client, admin_env, monkeypatch, kind, decision):
    calls = fake_claim(monkeypatch, {"claim_type": kind, "status": "신청"})
    response = client.post(f"{BASE_URL}/7/claim", headers=HEADERS, json={"decision": decision})
    assert response.status_code == 200
    assert calls == [("resolve", 7, decision)]


@pytest.mark.parametrize("claim, resolved, status, code", [
    (None, 1, 404, "CLAIM_NOT_FOUND"),
    ({"claim_type": "취소", "status": "완료"}, 1, 409, "CLAIM_NOT_RESOLVABLE"),
    ({"claim_type": "반품", "status": "완료"}, 1, 409, "CLAIM_ALREADY_RESOLVED"),
    ({"claim_type": "반품", "status": "신청"}, 0, 409, "CLAIM_ALREADY_RESOLVED"),
])
def test_resolve_claim_rejects_invalid_state(client, admin_env, monkeypatch, claim, resolved, status, code):
    calls = fake_claim(monkeypatch, claim, resolved)
    response = client.post(f"{BASE_URL}/7/claim", headers=HEADERS, json={"decision": "완료"})
    assert response.status_code == status
    assert response.json()["error"]["code"] == code
    assert not any(call[0] in ("restock", "refund") for call in calls)


def test_resolve_claim_requires_token_and_valid_decision(client, admin_env):
    assert client.post(f"{BASE_URL}/7/claim", json={"decision": "완료"}).status_code == 401
    assert client.post(f"{BASE_URL}/7/claim", headers=HEADERS, json={"decision": "보류"}).status_code == 422


def test_resolve_claim_sql_only_updates_pending_claims():
    db = MagicMock()
    repository.resolve_claim(db, 7, "거절")
    sql, params = str(db.execute.call_args.args[0]), db.execute.call_args.args[1]
    assert "status='신청'" in sql and "processed_at=CURRENT_TIMESTAMP" in sql
    assert params == {"oid": 7, "status": "거절"}
    repository.refund_payment(db, 7)
    assert "refunded_at IS NULL" in str(db.execute.call_args.args[0])


def test_advance_stage_moves_one_step(client, admin_env, monkeypatch):
    calls = fake_state(monkeypatch, {"stage": 1, "claimed": 0})
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": 1})
    assert response.status_code == 200
    assert response.json()["data"] == {"order_id": 7, "stage": 2}
    assert calls == [(7, 1)]


@pytest.mark.parametrize("state,expected,code", [
    (None, 0, "ORDER_NOT_FOUND"),
    ({"stage": 0, "claimed": 1}, 0, "ORDER_CLAIMED"),
    ({"stage": 3, "claimed": 0}, 2, "ORDER_COMPLETED"),
    ({"stage": 2, "claimed": 0}, 1, "STAGE_CHANGED"),
    ({"stage": 1, "claimed": 0, "has_shipment": 1}, 1, "ORDER_HAS_SHIPMENT"),
])
def test_advance_stage_rejects_invalid_state(client, admin_env, monkeypatch, state, expected, code):
    calls = fake_state(monkeypatch, state)
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": expected})
    assert response.json()["error"]["code"] == code
    assert response.status_code == (404 if code == "ORDER_NOT_FOUND" else 409)
    assert calls == []


def test_advance_stage_conflict_when_update_misses(client, admin_env, monkeypatch):
    fake_state(monkeypatch, {"stage": 1, "claimed": 0}, advanced=0)
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": 1})
    assert response.status_code == 409
    assert response.json()["error"]["code"] == "STAGE_CHANGED"


def test_cannot_request_beyond_final_stage(client, admin_env):
    response = client.post(f"{BASE_URL}/7/stage", headers=HEADERS, json={"expected_stage": 3})
    assert response.status_code == 422


def test_elapsed_progress_sql_only_moves_forward_without_claims():
    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = [7, 9]
    order_progress.progress_by_elapsed_time(db, 600, user_id=3)
    (select, selected), (update, updated) = [call.args for call in db.execute.call_args_list]
    assert "o.user_id=:uid" in str(select)
    assert selected == {"interval": 600, "uid": 3, "after": 0, "batch": order_progress.BATCH_SIZE}
    assert updated == {"interval": 600, "ids": [7, 9]}
    for sql in (str(select), str(update)):
        assert "LEAST(3" in sql and "o.stage<LEAST" in sql
        assert "NOT EXISTS (SELECT 1 FROM order_claims" in sql


def test_elapsed_progress_reads_shipments_without_locking():
    # UPDATE 안에서 shipments를 조회하면 InnoDB가 빈 구간을 잠가 동시 결제가 교착할 수 있다.
    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = [7]
    order_progress.progress_by_elapsed_time(db, 600)
    select, update = [str(call.args[0]) for call in db.execute.call_args_list]
    assert "FROM shipments" in select and "FOR UPDATE" not in select
    assert "shipments" not in update


def test_elapsed_progress_skips_update_when_nothing_is_due():
    db = MagicMock()
    db.execute.return_value.scalars.return_value.all.return_value = []
    assert order_progress.progress_by_elapsed_time(db, 600) == 0
    assert db.execute.call_count == 1


@pytest.mark.parametrize("count, batches", [(5, [2, 2, 1]), (4, [2, 2])])
def test_elapsed_progress_updates_every_due_order_in_batches(monkeypatch, count, batches):
    monkeypatch.setattr(order_progress, "BATCH_SIZE", 2)
    due, updated = list(range(10, 10 + count)), []

    class Connection:
        def execute(self, statement, params):
            result = MagicMock()
            if "UPDATE" in str(statement):
                updated.append(params["ids"])
                result.rowcount = len(params["ids"])
            else:
                assert "ORDER BY o.order_id" in str(statement) and "LIMIT :batch" in str(statement)
                rows = [oid for oid in due if oid > params["after"]][:params["batch"]]
                result.scalars.return_value.all.return_value = rows
            return result

    assert order_progress.progress_by_elapsed_time(Connection(), 600) == count
    assert [len(ids) for ids in updated] == batches
    assert [oid for ids in updated for oid in ids] == due


def test_elapsed_progress_disabled_when_interval_zero():
    db = MagicMock()
    assert order_progress.progress_by_elapsed_time(db, 0) == 0
    db.execute.assert_not_called()
