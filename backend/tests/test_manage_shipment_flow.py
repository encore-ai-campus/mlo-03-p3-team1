# 출고 작업 스위치를 켜고 끄는 서버 명령을 검사합니다.
import pytest
from sqlalchemy import text

from common.shipment import settings
from common.shipment.workflow import utc_now
from scripts.manage_shipment_flow import change, set_minutes, set_workers, status

pytestmark = pytest.mark.filterwarnings("ignore:The default datetime adapter")


@pytest.fixture
def db(shipment_db):
    return shipment_db


def enabled(engine):
    with engine.connect() as c:
        return settings.flow_enabled(c)


def test_switch_is_off_before_first_change(db):
    assert status(db) == ("꺼짐", None, None)


def test_turn_on_and_off_records_admin(db):
    change(db, True, " Admin@Example.com ", without_worker=True)
    assert enabled(db) is True
    assert status(db)[0] == "켜짐" and status(db)[2] == "admin@example.com"
    change(db, False, "admin@example.com")
    assert enabled(db) is False


@pytest.mark.parametrize("email", ["none@example.com", "old@example.com"])
def test_only_active_admin_can_change(db, email):
    with pytest.raises(ValueError, match="관리자"):
        change(db, False, email)


def test_turning_on_needs_running_worker(db):
    # 자동 작업자가 멈춰 있을 때 켜면 새 주문이 피킹 대기에서 멈춘다.
    with pytest.raises(ValueError, match="자동 작업자"):
        change(db, True, "admin@example.com")
    assert enabled(db) is False
    with db.begin() as c:
        settings.mark_worker(c, utc_now())
    change(db, True, "admin@example.com")
    assert enabled(db) is True


def test_minutes_are_changed_by_name_and_checked(db):
    set_minutes(db, "wait", 30, "admin@example.com")
    with db.connect() as c:
        assert settings.minutes(c)["wait"] == 30
    for name, value in (("wait", -1), ("wait", 10081), ("none", 5)):
        with pytest.raises(ValueError):
            set_minutes(db, name, value, "admin@example.com")


def test_workers_are_changed_per_center(db):
    for count in (6, 0):
        set_workers(db, "DC-1", "PICKING", count, "admin@example.com")
        with db.connect() as c:
            crew = settings.workers(c)
            assert crew["DC-1"]["PICKING"] == count and crew["DC-1"]["PACKING"] == 3
    for center, task, count in (("ST-1", "PICKING", 1), ("NONE", "PICKING", 1), ("DC-1", "SLEEP", 1), ("DC-1", "PICKING", 1000)):
        with pytest.raises(ValueError):
            set_workers(db, center, task, count, "admin@example.com")
    with db.connect() as c:
        assert c.execute(text("SELECT COUNT(*) FROM warehouse_workforce")).scalar() == 1
