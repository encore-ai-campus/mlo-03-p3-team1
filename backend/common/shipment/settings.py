# 출고 작업의 스위치와 설정입니다. DB에서 읽으므로 바꾸면 재시작 없이 다음 요청부터 적용됩니다.
from datetime import datetime, timedelta, timezone

from sqlalchemy import text

FLOW_ENABLED = "shipment_flow_enabled"
PROMISED_HOURS = "shipment_promised_hours"
DEFAULT_PROMISED_HOURS = 24
WORKER_SEEN = "shipment_worker_seen_at"
WORKER_TIMEOUT = timedelta(seconds=60)
# 이름 → (설정 키, 기본값). 단위는 분이다.
MINUTES = {
    "wait": ("shipment_pick_wait_minutes", 10),       # 피킹 시작 전 대기. 고객이 직접 취소할 수 있는 시간이다.
    "pick": ("shipment_pick_minutes", 3),
    "pick_item": ("shipment_pick_item_minutes", 1),   # 상품 종류마다 더하는 피킹 시간
    "pack": ("shipment_pack_minutes", 3),
    "ship": ("shipment_ship_minutes", 2),
    "delivery": ("shipment_delivery_minutes", 60),    # 출고부터 배송 완료까지
}
MAX_MINUTES = 10080
TASKS = ("PICKING", "PACKING", "SHIPPING")
# 센터 종류별 기본 인원. 다르게 할 센터만 warehouse_workforce에 저장한다.
DEFAULT_WORKERS = {
    "중앙 물류센터": {"PICKING": 4, "PACKING": 3, "SHIPPING": 2},
    "지역 물류센터": {"PICKING": 2, "PACKING": 2, "SHIPPING": 1},
}


def flow_enabled(connection):
    """새 주문에 출고 작업을 만들지 여부. 값이 없거나 잘못됐으면 꺼진 것으로 본다."""
    return _read(connection, FLOW_ENABLED) == "true"


def promised_hours(connection):
    """주문 후 출고 기한까지의 시간. 값이 없거나 잘못됐으면 기본값을 써서 결제가 막히지 않게 한다."""
    value = _read(connection, PROMISED_HOURS)
    try:
        hours = int(value)
    except (TypeError, ValueError):
        return DEFAULT_PROMISED_HOURS
    return hours if 1 <= hours <= 720 else DEFAULT_PROMISED_HOURS


def minutes(connection):
    """단계별 작업 시간(분). 값이 없거나 잘못된 항목은 기본값을 쓴다."""
    saved = dict(connection.execute(text("SELECT setting_key, setting_value FROM logistics_settings")).all())
    result = {}
    for name, (key, default) in MINUTES.items():
        value = str(saved.get(key, ""))
        result[name] = int(value) if value.isdecimal() and int(value) <= MAX_MINUTES else default
    return result


def workers(connection):
    """물류센터 ID → 작업별 인원"""
    crew = {warehouse_id: dict(DEFAULT_WORKERS[kind]) for warehouse_id, kind in connection.execute(text(
        "SELECT warehouse_id, facility_type FROM warehouse")) if kind in DEFAULT_WORKERS}
    for warehouse_id, task, count in connection.execute(text(
            "SELECT warehouse_id, task, worker_count FROM warehouse_workforce")):
        if warehouse_id in crew:
            crew[warehouse_id][task] = count
    return crew


def mark_worker(connection, now):
    """자동 작업자가 정상 동작 중임을 남긴다."""
    save(connection, WORKER_SEEN, now.isoformat(), None)


def worker_seen_at(connection):
    try:
        return datetime.fromisoformat(_read(connection, WORKER_SEEN))
    except (TypeError, ValueError):
        return None


def worker_alive(connection, now):
    seen = worker_seen_at(connection)
    return seen is not None and abs(now - seen) <= WORKER_TIMEOUT


def save(connection, key, value, admin_id):
    values = {"key": key, "value": value, "now": datetime.now(timezone.utc).replace(tzinfo=None), "admin": admin_id}
    updated = connection.execute(text("""
        UPDATE logistics_settings SET setting_value=:value, updated_at=:now, updated_by=:admin WHERE setting_key=:key
    """), values).rowcount
    if not updated:
        connection.execute(text("""
            INSERT INTO logistics_settings (setting_key, setting_value, updated_at, updated_by)
            VALUES (:key, :value, :now, :admin)
        """), values)


def _read(connection, key):
    return connection.execute(text("SELECT setting_value FROM logistics_settings WHERE setting_key=:key"),
                              {"key": key}).scalar()
