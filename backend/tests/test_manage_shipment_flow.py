# 출고 작업 스위치를 켜고 끄는 서버 명령을 검사합니다.
import pytest
from sqlalchemy import create_engine, text

from common.shipment import settings
from scripts.manage_shipment_flow import change, status

pytestmark = pytest.mark.filterwarnings("ignore:The default datetime adapter")


@pytest.fixture
def db(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'flow.db'}")
    with engine.begin() as c:
        c.execute(text("CREATE TABLE logistics_settings (setting_key PRIMARY KEY, setting_value, updated_at, updated_by)"))
        c.execute(text("CREATE TABLE admin_users (admin_id INTEGER PRIMARY KEY, email, is_active)"))
        c.execute(text("INSERT INTO admin_users VALUES (3,'admin@example.com',1),(4,'old@example.com',0)"))
    yield engine
    engine.dispose()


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


def test_turning_on_needs_confirmation_while_no_worker_exists(db):
    # 자동 작업자(2단계)가 없을 때 켜면 새 주문이 피킹 대기에서 멈춘다.
    with pytest.raises(ValueError, match="자동 작업자"):
        change(db, True, "admin@example.com")
    assert enabled(db) is False
