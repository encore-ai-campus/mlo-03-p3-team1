"""새 주문에 출고 작업(피킹·포장·출고)을 만들지 정하는 스위치와 자동 작업자 설정. backend/에서 실행한다.

    python -m scripts.manage_shipment_flow status
    python -m scripts.manage_shipment_flow off --admin admin@example.com
    python -m scripts.manage_shipment_flow on --admin admin@example.com
    python -m scripts.manage_shipment_flow minutes wait 30 --admin admin@example.com
    python -m scripts.manage_shipment_flow workers DC-01 PICKING 6 --admin admin@example.com

바꾸면 재시작 없이 적용된다. 끄거나 켜도 이미 만든 출고 작업에는 영향이 없다.
자동 작업자가 멈춰 있으면 새 주문이 피킹 대기에서 멈추므로 켤 수 없다. 시험할 때만 --without-worker를 붙인다.
"""
import argparse
import sys

from dotenv import load_dotenv
from sqlalchemy import text

from common.shipment import settings, workflow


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
    with engine.begin() as connection:
        admin_id = _admin_id(connection, email)
        if enabled and not without_worker and not settings.worker_alive(connection, workflow.utc_now()):
            raise ValueError("자동 작업자가 멈춰 있어 새 주문이 피킹 대기에서 멈춥니다. 시험하려면 --without-worker를 붙이세요.")
        settings.save(connection, settings.FLOW_ENABLED, "true" if enabled else "false", admin_id)


def set_minutes(engine, name, value, email):
    if name not in settings.MINUTES or not 0 <= value <= settings.MAX_MINUTES:
        raise ValueError(f"항목은 {', '.join(settings.MINUTES)}, 값은 0~{settings.MAX_MINUTES}분이어야 합니다.")
    with engine.begin() as connection:
        settings.save(connection, settings.MINUTES[name][0], str(value), _admin_id(connection, email))


def set_workers(engine, warehouse_id, task, count, email):
    with engine.begin() as connection:
        _admin_id(connection, email)
        if warehouse_id not in settings.workers(connection):
            raise ValueError("물류센터 ID가 아닙니다.")
        if task not in settings.TASKS or not 0 <= count <= 99:
            raise ValueError(f"작업은 {', '.join(settings.TASKS)}, 인원은 0~99명이어야 합니다.")
        values = {"warehouse": warehouse_id, "task": task, "count": count}
        if not connection.execute(text("""
            UPDATE warehouse_workforce SET worker_count=:count WHERE warehouse_id=:warehouse AND task=:task
        """), values).rowcount:
            connection.execute(text("INSERT INTO warehouse_workforce VALUES (:warehouse, :task, :count)"), values)


def _admin_id(connection, email):
    admin_id = connection.execute(text("SELECT admin_id FROM admin_users WHERE email=:email AND is_active=1"),
                                  {"email": email.strip().lower()}).scalar()
    if admin_id is None:
        raise ValueError("사용 중인 관리자 이메일이 아닙니다.")
    return admin_id


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("status")
    for name in ("on", "off"):
        command = commands.add_parser(name)
        command.add_argument("--admin", required=True, help="바꾸는 관리자의 이메일")
        if name == "on":
            command.add_argument("--without-worker", action="store_true", help="자동 작업자 없이 켠다 (시험용)")
    command = commands.add_parser("minutes")
    command.add_argument("name", choices=settings.MINUTES)
    command.add_argument("value", type=int)
    command.add_argument("--admin", required=True, help="바꾸는 관리자의 이메일")
    command = commands.add_parser("workers")
    command.add_argument("warehouse_id")
    command.add_argument("task", choices=settings.TASKS)
    command.add_argument("count", type=int)
    command.add_argument("--admin", required=True, help="바꾸는 관리자의 이메일")
    args = parser.parse_args()

    from common.database.connection import get_engine
    load_dotenv()
    engine = get_engine()
    try:
        if args.command in ("on", "off"):
            change(engine, args.command == "on", args.admin, getattr(args, "without_worker", False))
        elif args.command == "minutes":
            set_minutes(engine, args.name, args.value, args.admin)
        elif args.command == "workers":
            set_workers(engine, args.warehouse_id, args.task, args.count, args.admin)
    except ValueError as error:
        sys.exit(str(error))
    label, changed_at, email = status(engine)
    print(f"출고 작업: {label}" + (f" (마지막 변경 {changed_at} UTC, {email or '알 수 없음'})" if changed_at else ""))
    with engine.connect() as connection:
        alive = settings.worker_alive(connection, workflow.utc_now())
        print(f"자동 작업자: {'동작 중' if alive else '멈춤'} (마지막 확인 {settings.worker_seen_at(connection) or '없음'} UTC)")
        print("작업 시간(분):", ", ".join(f"{name} {value}" for name, value in settings.minutes(connection).items()))


if __name__ == "__main__":
    main()
