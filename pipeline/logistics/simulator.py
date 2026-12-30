"""하루치 출고 작업을 만들어 시뮬레이션 토픽 두 개로 보내고, 정답 집계를 파일로 남긴다.

    python pipeline/logistics/simulator.py --orders 3000 --seed 7 --answer answer.json                     # 만들기만 한다
    python pipeline/logistics/simulator.py --orders 3000 --seed 7 --answer answer.json --bootstrap <브로커>  # 전송까지 한다

실제 토픽에는 보내지 않는다. 메시지 형식은 backend/common/shipment/workflow.py와 Debezium이 만드는 것과 같고,
이벤트 본문과 상태 행에 simulation_run_id가 더 있다. 같은 시드와 실행 ID는 항상 같은 메시지를 만든다.
"""
import argparse
import heapq
import json
import random
import time
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

EVENT_TOPIC, STATE_TOPIC = "event_logistics_shipment_sim", "cdc_logistics_shipment_sim"
KST = timezone(timedelta(hours=9))
# 센터 → (주문 비중, 피킹·포장·출고 인원). 인원에 비해 주문이 많은 센터에서 병목이 생긴다.
CENTERS = {"DC-01": (45, (4, 3, 2)), "DC-02": (20, (4, 3, 2)), "MFC-101": (25, (2, 2, 1)), "MFC-400": (10, (2, 2, 1))}
# 시간대별 주문 비중 (한국 시간 0~23시). 오후에 몰린다.
HOURS = (1, 1, 1, 1, 1, 1, 2, 3, 4, 5, 6, 7, 8, 12, 14, 14, 12, 9, 7, 6, 5, 4, 3, 2)
WAIT, DELIVERY = timedelta(minutes=10), timedelta(minutes=60)
STATUS_OF = {"ORDER_CREATED": "REQUESTED", "PICKING_STARTED": "PICKING", "PICKING_COMPLETED": "PICKED",
             "PACKING_STARTED": "PACKING", "PACKING_COMPLETED": "PACKED", "SHIPPING_COMPLETED": "SHIPPED",
             "DELIVERY_COMPLETED": "DELIVERED", "ORDER_CANCELED": "CANCELED"}
UNSHIPPED = ("REQUESTED", "PICKING", "PICKED", "PACKING", "PACKED")
# cdc_logistics_shipment의 칼럼 형식. Debezium은 DATETIME(6)을 마이크로초 정수로, ENUM을 문자열로 보낸다.
COLUMNS = {"shipment_id": "int64", "order_id": "int64", "warehouse_id": "string", "status": "string",
           "status_changed_at": "int64", "item_count": "int32", "total_quantity": "int64", "promised_ship_at": "int64",
           "created_at": "int64", "simulation_run_id": "string"}


def simulate(day, orders, seed, run_id, cancel_rate=0.03):
    """하루 동안 접수된 주문의 이벤트를 시각 순서로 돌려준다. 하루가 끝날 때 남은 작업은 진행 중으로 남는다."""
    rng = random.Random(seed)
    start = datetime.combine(day, datetime.min.time(), KST).astimezone(timezone.utc)
    end = start + timedelta(days=1)
    # 실행마다 출고 번호가 겹치지 않아야 상태 문서를 서로 덮어쓰지 않는다.
    base = (uuid5(NAMESPACE_URL, run_id).int % 1_000_000_000) * 1_000_000
    hours = rng.choices(range(24), HOURS, k=orders)
    created = sorted(start + timedelta(hours=h, microseconds=rng.randrange(3_600_000_000)) for h in hours)
    names, weights = list(CENTERS), [weight for weight, _ in CENTERS.values()]
    crews = {name: [[(start, n) for n in range(1, count + 1)] for count in crew] for name, (_, crew) in CENTERS.items()}
    waiting = [defaultdict(list) for _ in range(3)]
    shipments, events = [], []

    def record(at, shipment, kind, worker=None, available=None):
        if at < end:
            events.append((at, shipment, kind, worker, available))

    for number, at in enumerate(created, start=1):
        kinds = rng.choices((1, 2, 3), (85, 10, 5))[0]
        lots = []
        for product_id in rng.sample(range(1, 11001), kinds):
            quantity, lot_id = rng.choices((1, 2, 3, 5), (70, 18, 8, 4))[0], product_id * 10
            first = rng.randrange(1, quantity) if quantity > 1 and rng.random() < 0.3 else quantity
            lots.append({"product_id": product_id, "lot_id": lot_id, "quantity": first})
            if first < quantity:
                lots.append({"product_id": product_id, "lot_id": lot_id + 1, "quantity": quantity - first})
        shipment = {"shipment_id": base + number, "order_id": base + number, "warehouse_id": rng.choices(names, weights)[0],
                    "item_count": kinds, "total_quantity": sum(line["quantity"] for line in lots),
                    "created_at": at, "promised_ship_at": at + timedelta(hours=24), "lots": lots}
        shipments.append(shipment)
        record(at, shipment, "ORDER_CREATED")
        if rng.random() < cancel_rate:
            record(at + WAIT * rng.random(), shipment, "ORDER_CANCELED")
        else:
            waiting[0][shipment["warehouse_id"]].append((at + WAIT, number, shipment))

    tasks = (("PICKING_STARTED", "PICKING_COMPLETED", lambda s: 3 + s["item_count"]),
             ("PACKING_STARTED", "PACKING_COMPLETED", lambda s: 3), (None, "SHIPPING_COMPLETED", lambda s: 2))
    for index, (begin, finish, minutes) in enumerate(tasks):
        for center in names:
            crew, before = crews[center][index], sum(CENTERS[center][1][:index])
            heapq.heapify(crew)
            for ready, number, shipment in sorted(waiting[index][center], key=lambda row: row[:2]):
                free, worker = heapq.heappop(crew)
                started = max(ready, free)
                done = started + timedelta(minutes=minutes(shipment) * rng.uniform(0.8, 1.3))
                heapq.heappush(crew, (done, worker))
                name = f"AUTO-{center}-{before + worker:02d}"
                if begin:
                    record(started, shipment, begin, name, len(crew))
                record(done, shipment, finish, name, len(crew))
                if index < 2:
                    waiting[index + 1][center].append((done, number, shipment))
                else:
                    record(done + DELIVERY, shipment, "DELIVERY_COMPLETED", "AUTO-DELIVERY")
    events.sort(key=lambda row: (row[0], row[1]["shipment_id"], list(STATUS_OF).index(row[2])))
    return shipments, events


def event_body(at, shipment, kind, worker, available, run_id):
    body = {"schema_version": 1, "event_id": str(uuid5(NAMESPACE_URL, f"{run_id}/{shipment['shipment_id']}/{kind}")),
            "event_type": kind, "event_time": _iso(at), "order_id": shipment["order_id"], "shipment_id": shipment["shipment_id"],
            "warehouse_id": shipment["warehouse_id"], "worker_id": worker, "item_count": shipment["item_count"],
            "total_quantity": shipment["total_quantity"], "available_workers": available,
            "promised_ship_at": _iso(shipment["promised_ship_at"]), "simulation_run_id": run_id}
    if kind in ("ORDER_CREATED", "PICKING_COMPLETED"):
        body["lots"] = shipment["lots"]
    return body


def state_message(at, shipment, status, previous, run_id):
    """Debezium이 shipments 행 변경을 보낼 때와 같은 키와 값 (JsonConverter, schemas.enable=true)"""
    def row(status, changed_at):
        return {"shipment_id": shipment["shipment_id"], "order_id": shipment["order_id"], "warehouse_id": shipment["warehouse_id"],
                "status": status, "status_changed_at": _micros(changed_at), "item_count": shipment["item_count"],
                "total_quantity": shipment["total_quantity"], "promised_ship_at": _micros(shipment["promised_ship_at"]),
                "created_at": _micros(shipment["created_at"]), "simulation_run_id": run_id}
    columns = [{"type": kind, "optional": False, "field": name} for name, kind in COLUMNS.items()]
    side = {"type": "struct", "fields": columns, "optional": True}
    key = {"schema": {"type": "struct", "fields": columns[:1], "optional": False}, "payload": {"shipment_id": shipment["shipment_id"]}}
    value = {"schema": {"type": "struct", "optional": False, "fields": [
                 {**side, "field": "before"}, {**side, "field": "after"}, {"type": "string", "optional": False, "field": "op"},
                 {"type": "int64", "optional": True, "field": "ts_ms"}]},
             "payload": {"before": row(*previous) if previous else None, "after": row(status, at),
                         "op": "u" if previous else "c", "ts_ms": _micros(at) // 1000}}
    return key, value


def messages(events, seed, run_id, duplicate=0.03, late=0.02, broken=0.01):
    """보낼 순서대로 (토픽, 키, 값)을 돌려준다. 두 번 보내기, 늦게 보내기, 잘못된 형식을 섞는다."""
    rng = random.Random(f"{seed}/faults")
    queue, previous, counts = [], {}, Counter()
    for position, (at, shipment, kind, worker, available) in enumerate(events):
        key = str(shipment["shipment_id"]).encode()
        value = _json(event_body(at, shipment, kind, worker, available, run_id))
        delay = rng.randrange(20, 2000) if rng.random() < late else 0
        counts["late"] += bool(delay)
        queue.append((position + delay, len(queue), EVENT_TOPIC, key, value))
        if rng.random() < duplicate:
            counts["duplicate"] += 1
            queue.append((position + delay + rng.randrange(1, 500), len(queue), EVENT_TOPIC, key, value))
        if rng.random() < broken:
            counts["broken"] += 1
            queue.append((position, len(queue), EVENT_TOPIC, key, _broken(rng, value, counts["broken"])))
        state = (STATUS_OF[kind], at)
        state_key, state_value = state_message(at, shipment, *state[:1], previous.get(key), run_id)
        previous[key] = state
        # 같은 행의 변경은 항상 순서대로 온다.
        queue.append((position, len(queue), STATE_TOPIC, _json(state_key), _json(state_value)))
    queue.sort(key=lambda row: row[:2])
    return [row[2:] for row in queue], counts


def answers(shipments, events, counts, run_id, day):
    """저장소와 비교할 정답. 고장 난 메시지는 어느 집계에도 넣지 않는다."""
    status, steps = {}, defaultdict(dict)
    five, centers = defaultdict(Counter), defaultdict(Counter)
    for at, shipment, kind, _, _ in events:
        status[shipment["shipment_id"]] = STATUS_OF[kind]
        steps[shipment["shipment_id"]][kind] = at
        if kind in ("ORDER_CREATED", "SHIPPING_COMPLETED", "ORDER_CANCELED"):
            name = {"ORDER_CREATED": "ordered", "SHIPPING_COMPLETED": "shipped", "ORDER_CANCELED": "canceled"}[kind]
            five[_iso(at.replace(minute=at.minute // 5 * 5, second=0, microsecond=0))][name] += 1
            centers[shipment["warehouse_id"]][name] += 1
    spans = {"picking": ("PICKING_STARTED", "PICKING_COMPLETED"), "packing": ("PACKING_STARTED", "PACKING_COMPLETED"),
             "order_to_ship": ("ORDER_CREATED", "SHIPPING_COMPLETED")}
    seconds = {name: [(row[b] - row[a]).total_seconds() for row in steps.values() if a in row and b in row]
               for name, (a, b) in spans.items()}
    by_status = Counter(status.values())
    return {"simulation_run_id": run_id, "day": day.isoformat(), "shipments": len(shipments), "events": len(events),
            "messages": dict(counts), "events_by_type": dict(Counter(row[2] for row in events)), "status": dict(by_status),
            "unprocessed": sum(by_status[name] for name in UNSHIPPED), "warehouses": {k: dict(v) for k, v in centers.items()},
            "five_minutes": {k: dict(v) for k, v in sorted(five.items())},
            "average_seconds": {k: round(sum(v) / len(v), 3) if v else None for k, v in seconds.items()}}


def send(rows, bootstrap, rate):
    from kafka import KafkaProducer

    # 토픽이 없으면 자동으로 만들지 않고 실패하게 해 파티션 수가 다른 토픽이 생기는 것을 막는다.
    producer = KafkaProducer(bootstrap_servers=bootstrap.split(","), acks="all", linger_ms=20, allow_auto_create_topics=False)
    try:
        for topic in (EVENT_TOPIC, STATE_TOPIC):
            if not producer.partitions_for(topic):
                raise SystemExit(f"토픽이 없습니다: {topic}")
        started, futures = time.monotonic(), []
        for number, (topic, key, value) in enumerate(rows):
            if rate and (ahead := number / rate - (time.monotonic() - started)) > 0:
                time.sleep(ahead)
            futures.append(producer.send(topic, key=key, value=value))
        for future in futures:
            future.get(timeout=60)
    finally:
        producer.close()


def _broken(rng, value, number):
    body = json.loads(value)
    kind = number % 4
    if kind == 0:
        return value[:len(value) // 2]                       # 잘린 JSON
    body["event_id"] = f"broken-{number}-{body['event_id']}"
    if kind == 1:
        del body["event_type"]                               # 필수 항목 없음
    elif kind == 2:
        body["event_type"] = "PICKING_PAUSED"                # 모르는 종류
    else:
        body["event_time"] = rng.choice(("어제", "", None))   # 시각 오류
    return _json(body)


def _json(value):
    return json.dumps(value, ensure_ascii=False).encode()


def _iso(value):
    return value.isoformat(timespec="microseconds")


def _micros(value):
    return (value - datetime(1970, 1, 1, tzinfo=timezone.utc)) // timedelta(microseconds=1)


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--orders", type=int, default=3000)
    parser.add_argument("--day", type=lambda value: datetime.strptime(value, "%Y-%m-%d").date(),
                        default=(datetime.now(KST) - timedelta(days=1)).date(), help="한국 날짜 (기본: 어제)")
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--run-id", help="기본: 현재 시각과 시드로 만든다")
    parser.add_argument("--answer", type=Path, required=True, help="정답 집계를 저장할 파일")
    parser.add_argument("--bootstrap", help="지정하면 시뮬레이션 토픽으로 보낸다")
    parser.add_argument("--rate", type=float, default=0, help="초당 메시지 수 (0은 제한 없음)")
    args = parser.parse_args()
    run_id = args.run_id or f"{datetime.now(KST):%Y%m%d%H%M%S}-{args.seed}"
    shipments, events = simulate(args.day, args.orders, args.seed, run_id)
    rows, counts = messages(events, args.seed, run_id)
    result = answers(shipments, events, counts, run_id, args.day)
    args.answer.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"실행 ID {run_id}: 주문 {len(shipments)}건, 이벤트 {len(events)}건, 메시지 {len(rows)}건 {dict(counts)}")
    if args.bootstrap:
        send(rows, args.bootstrap, args.rate)
        print("전송 완료")


if __name__ == "__main__":
    main()
