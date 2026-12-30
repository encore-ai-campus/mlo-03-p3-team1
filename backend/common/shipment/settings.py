# 출고 작업의 스위치와 설정입니다. DB에서 읽으므로 바꾸면 재시작 없이 다음 요청부터 적용됩니다.
from datetime import datetime, timezone

from sqlalchemy import text

FLOW_ENABLED = "shipment_flow_enabled"
PROMISED_HOURS = "shipment_promised_hours"
DEFAULT_PROMISED_HOURS = 24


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
