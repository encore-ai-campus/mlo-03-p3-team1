# 출고 자동 작업자입니다. 단계별 작업 시간과 센터 인원에 맞춰 피킹부터 배송 완료까지 진행합니다.
# API와 별도의 systemd 서비스로, backend/에서 python -m services.inventory.shipment_worker 로 실행합니다.
# 여러 서버에 띄워도 DB의 이름 잠금을 가진 하나만 일하고, 그 하나가 멈추면 다른 하나가 이어받습니다.
import json
import logging
import signal
import threading
from collections import defaultdict
from datetime import timedelta

from dotenv import load_dotenv
from sqlalchemy import bindparam, text
from sqlalchemy.exc import DBAPIError

from common.core.exceptions import AppException
from common.shipment import settings, workflow

logger = logging.getLogger("shipment_worker")

INTERVAL_SECONDS = 5
MARK_EVERY = timedelta(seconds=15)
BATCH = 200            # 한 번에 배송 완료로 바꾸는 최대 건수. 남은 것은 다음 번에 처리한다.
SPARE = 20             # 실패하는 작업이 앞을 막지 않게 더 읽어 두는 건수
RETRY_LATER = {1205, 1213}  # 잠금 대기 시간 초과, 교착
LOCK = "CONCAT('omni_shipment_worker:', DATABASE())"


def tick(engine):
    """지금 끝낼 작업을 끝내고, 빈 인원만큼 새 작업을 시작한다."""
    with engine.connect() as connection:
        minutes, crew = settings.minutes(connection), settings.workers(connection)
    _deliver(engine, minutes)
    _ship(engine, minutes, crew)
    _finish(engine, minutes, crew)
    # 포장을 먼저 시작해야 방금 피킹을 끝낸 주문이 다음 번까지 기다리지 않는다.
    _start(engine, crew, "PACKING", waiting="PICKED", since=workflow.utc_now())
    _start(engine, crew, "PICKING", waiting="REQUESTED", since=workflow.utc_now() - timedelta(minutes=minutes["wait"]))


def _deliver(engine, minutes):
    due = workflow.utc_now() - timedelta(minutes=minutes["delivery"])
    for shipment_id in _read(engine, """
            SELECT shipment_id FROM shipments WHERE status='SHIPPED' AND status_changed_at<=:due
            ORDER BY status_changed_at LIMIT :limit""", due=due, limit=BATCH):
        _advance(engine, shipment_id[0], "DELIVERY_COMPLETED", "AUTO-DELIVERY", None)


def _ship(engine, minutes, crew):
    """출고는 시작 이벤트가 없다. 한 명이 작업 시간마다 한 건씩 내보내도록 최근 출고 건수로 제한한다."""
    now = workflow.utc_now()
    due = now - timedelta(minutes=minutes["ship"])
    recent = dict(_read(engine, """
        SELECT warehouse_id, COUNT(*) FROM shipments WHERE status='SHIPPED' AND status_changed_at>:due
        GROUP BY warehouse_id""", due=due))
    for warehouse_id in _waiting_centers(engine, "PACKED"):
        people = crew.get(warehouse_id, {})
        limit, used = people.get("SHIPPING", 0), recent.get(warehouse_id, 0)
        numbers = _numbers(people, "SHIPPING")[used:]
        _work_oldest(engine, warehouse_id, "PACKED", due, "SHIPPING_COMPLETED", numbers, limit)


def _finish(engine, minutes, crew):
    now = workflow.utc_now()
    running = _running(engine, now)
    for warehouse_id, status, shipment_id, changed_at, item_count, worker_id in running:
        spent = minutes["pack"] if status == "PACKING" else minutes["pick"] + minutes["pick_item"] * item_count
        if workflow.as_datetime(changed_at) + timedelta(minutes=spent) <= now:
            people = crew.get(warehouse_id, {})
            # 관리자가 하다 만 작업은 시작한 자동 작업자가 없으므로 첫 번째 작업자가 끝낸 것으로 남긴다.
            worker_id = worker_id or _worker_id(warehouse_id, next(iter(_numbers(people, status)), 1))
            _advance(engine, shipment_id, f"{status}_COMPLETED", worker_id, people.get(status))


def _start(engine, crew, task, waiting, since):
    busy = defaultdict(list)
    for warehouse_id, status, _, _, _, worker_id in _running(engine, workflow.utc_now()):
        if status == task:
            busy[warehouse_id].append(worker_id)
    for warehouse_id in _waiting_centers(engine, waiting):
        people = crew.get(warehouse_id, {})
        limit, working = people.get(task, 0), busy[warehouse_id]
        numbers = [n for n in _numbers(people, task) if _worker_id(warehouse_id, n) not in working]
        _work_oldest(engine, warehouse_id, waiting, since, f"{task}_STARTED",
                     numbers[:max(0, limit - len(working))], limit)


def _work_oldest(engine, warehouse_id, status, since, event_type, numbers, available_workers):
    """오래된 작업부터 비어 있는 작업자 번호 하나에 하나씩 맡긴다."""
    if not numbers:
        return
    free = iter(numbers)
    number = next(free)
    for (shipment_id,) in _read(engine, """
            SELECT shipment_id FROM shipments
            WHERE status=:status AND warehouse_id=:warehouse AND status_changed_at<=:since
              AND (claimed_until IS NULL OR claimed_until<=:now)
            ORDER BY status_changed_at, shipment_id LIMIT :limit""",
            status=status, warehouse=warehouse_id, since=since, now=workflow.utc_now(), limit=len(numbers) + SPARE):
        if _advance(engine, shipment_id, event_type, _worker_id(warehouse_id, number), available_workers):
            number = next(free, None)
            if number is None:
                return


def _running(engine, now):
    """자동 작업자가 하고 있는 피킹·포장. 관리자가 맡은 작업은 빼고, 시작한 작업자 번호를 함께 돌려준다."""
    rows = _read(engine, """
        SELECT warehouse_id, status, shipment_id, status_changed_at, item_count FROM shipments
        WHERE status IN ('PICKING','PACKING') AND (claimed_until IS NULL OR claimed_until<=:now)
        ORDER BY status_changed_at, shipment_id""", now=now)
    if not rows:
        return []
    with engine.connect() as connection:
        started = {(aggregate_id, kind): json.loads(payload)["worker_id"] for aggregate_id, kind, payload in connection.execute(text("""
            SELECT aggregateid, type, payload FROM logistics_outbox
            WHERE aggregateid IN :ids AND type IN ('PICKING_STARTED','PACKING_STARTED')
        """).bindparams(bindparam("ids", expanding=True)), {"ids": [str(row[2]) for row in rows]})}
    result = []
    for row in rows:
        worker_id = started.get((str(row[2]), f"{row[1]}_STARTED")) or ""
        result.append((*row, worker_id if worker_id.startswith("AUTO-") else None))
    return result


def _waiting_centers(engine, status):
    return [row[0] for row in _read(engine, "SELECT DISTINCT warehouse_id FROM shipments WHERE status=:status ORDER BY 1",
                                    status=status)]


def _numbers(people, task):
    """센터 안에서 겹치지 않는 작업자 번호. 피킹, 포장, 출고 순서로 이어서 매긴다."""
    before = sum(people.get(name, 0) for name in settings.TASKS[:settings.TASKS.index(task)])
    return list(range(before + 1, before + people.get(task, 0) + 1))


def _worker_id(warehouse_id, number):
    return f"AUTO-{warehouse_id}-{number:02d}"


def _read(engine, sql, **values):
    with engine.connect() as connection:
        return [tuple(row) for row in connection.execute(text(sql), values)]


def _advance(engine, shipment_id, event_type, worker_id, available_workers):
    """작업 하나를 한 트랜잭션으로 진행한다. 실패한 작업은 남겨 두고 다음 번에 다시 시도한다."""
    try:
        with engine.begin() as connection:
            return workflow.advance(connection, shipment_id, event_type, worker_id, available_workers)
    except AppException as error:
        # 고른 뒤 고객이 취소했거나 관리자가 맡은 경우다.
        logger.info("건너뜀 shipment_id=%s %s %s", shipment_id, event_type, error.code)
    except DBAPIError as error:
        if not (error.orig.args and error.orig.args[0] in RETRY_LATER):
            raise
        logger.warning("잠금 충돌, 다음에 다시 시도 shipment_id=%s %s", shipment_id, event_type)
    except Exception:
        logger.exception("출고 작업 실패 shipment_id=%s %s", shipment_id, event_type)
    return False


def run(engine, stop, interval=INTERVAL_SECONDS):
    """stop이 켜질 때까지 반복한다. 이름 잠금을 얻지 못하면 기다리고, 오류가 나면 연결부터 다시 한다."""
    standby = False
    while not stop.is_set():
        try:
            # 잠금은 이 연결이 살아 있는 동안만 유지된다. 연결이 끊기면 DB가 풀어 준다.
            with engine.connect().execution_options(isolation_level="AUTOCOMMIT") as guard:
                if guard.execute(text(f"SELECT GET_LOCK({LOCK}, 0)")).scalar() == 1:
                    logger.info("자동 작업 시작")
                    standby = False
                    try:
                        _lead(engine, guard, stop, interval)
                    finally:
                        if not guard.invalidated:
                            guard.execute(text(f"SELECT RELEASE_LOCK({LOCK})"))
                elif not standby:
                    logger.info("다른 자동 작업자가 동작 중이라 대기합니다.")
                    standby = True
        except Exception:
            logger.exception("자동 작업 중단, 다시 시도합니다.")
        stop.wait(interval)


def _lead(engine, guard, stop, interval):
    marked = None
    while not stop.is_set():
        if guard.execute(text(f"SELECT IS_USED_LOCK({LOCK})=CONNECTION_ID()")).scalar() != 1:
            logger.warning("잠금을 잃어 대기로 돌아갑니다.")
            return
        tick(engine)
        now = workflow.utc_now()
        if marked is None or now - marked >= MARK_EVERY:
            with engine.begin() as connection:
                settings.mark_worker(connection, now)
            marked = now
        stop.wait(interval)


def main():
    from common.database.connection import get_engine

    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    stop = threading.Event()
    for name in (signal.SIGTERM, signal.SIGINT):
        signal.signal(name, lambda *_: stop.set())
    run(get_engine(), stop)
    logger.info("종료")


if __name__ == "__main__":
    main()
