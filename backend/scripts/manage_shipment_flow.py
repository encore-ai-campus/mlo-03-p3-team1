"""새 주문에 출고 작업(피킹·포장·출고)을 만들지 정하는 스위치. backend/에서 실행한다.

    python -m scripts.manage_shipment_flow status
    python -m scripts.manage_shipment_flow off --admin admin@example.com
    python -m scripts.manage_shipment_flow on --admin admin@example.com --without-worker

바꾸면 재시작 없이 다음 결제부터 적용된다. 이미 만든 출고 작업에는 영향이 없다.
자동 작업자가 아직 없어, 켜면 새 주문이 피킹 대기에서 멈춘다. 그래서 시험할 때만 --without-worker를 붙여 켠다.
"""
import argparse
import sys

from dotenv import load_dotenv
from sqlalchemy import text

from common.shipment import settings


def status(engine):
    """(켜짐·꺼짐, 마지막으로 바꾼 시각(UTC), 바꾼 관리자 이메일)"""
    with engine.connect() as connection:
        row = connection.execute(text("""
            SELECT s.updated_at, a.email FROM logistics_settings s
            LEFT JOIN admin_users a ON a.admin_id=s.updated_by WHERE s.setting_key=:key
        """), {"key": settings.FLOW_ENABLED}).first()
        label = "켜짐" if settings.flow_enabled(connection) else "꺼짐"
    return (label, *(row or (None, None)))


def change(engine, enabled, email, without_worker=False):
    if enabled and not without_worker:
        raise ValueError("자동 작업자가 없어 새 주문이 피킹 대기에서 멈춥니다. 시험하려면 --without-worker를 붙이세요.")
    with engine.begin() as connection:
        admin_id = connection.execute(text("SELECT admin_id FROM admin_users WHERE email=:email AND is_active=1"),
                                      {"email": email.strip().lower()}).scalar()
        if admin_id is None:
            raise ValueError("사용 중인 관리자 이메일이 아닙니다.")
        settings.save(connection, settings.FLOW_ENABLED, "true" if enabled else "false", admin_id)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    for name in ("on", "off"):
        command = commands.add_parser(name)
        command.add_argument("--admin", required=True, help="바꾸는 관리자의 이메일")
        if name == "on":
            command.add_argument("--without-worker", action="store_true", help="자동 작업자 없이 켠다 (시험용)")
    args = parser.parse_args()

    from common.database.connection import get_engine
    load_dotenv()
    engine = get_engine()
    if args.command != "status":
        try:
            change(engine, args.command == "on", args.admin, getattr(args, "without_worker", False))
        except ValueError as error:
            sys.exit(str(error))
    label, changed_at, email = status(engine)
    print(f"출고 작업: {label}" + (f" (마지막 변경 {changed_at} UTC, {email or '알 수 없음'})" if changed_at else ""))


if __name__ == "__main__":
    main()
