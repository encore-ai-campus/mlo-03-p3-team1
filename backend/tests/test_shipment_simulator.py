# 출고 시뮬레이터(pipeline/logistics)와 출고 커넥터 설정(infra/kafka_connect/shipment)을 검사합니다.
import importlib.util
import json
import re
from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
from pathlib import Path

import pytest

from common.shipment import settings, workflow

REPO = Path(__file__).resolve().parents[2]
CONNECTORS = REPO / "infra/kafka_connect/shipment"
DAY = date(2026, 12, 29)


def load(name):
    spec = importlib.util.spec_from_file_location(name, REPO / f"pipeline/logistics/{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


simulator, verifier = load("simulator"), load("verify_simulation")


@pytest.fixture(scope="module")
def run():
    shipments, events = simulator.simulate(DAY, 1500, 7, "test")
    rows, counts = simulator.messages(events, 7, "test")
    return shipments, events, rows, simulator.answers(shipments, events, counts, "test", DAY)


def parsed_events(rows):
    result = []
    for topic, key, value in rows:
        if topic == simulator.EVENT_TOPIC:
            try:
                result.append((key, json.loads(value)))
            except ValueError:
                result.append((key, None))
    return result


def test_same_seed_makes_same_messages(run):
    _, events = simulator.simulate(DAY, 1500, 7, "test")
    assert simulator.messages(events, 7, "test")[0] == run[2]
    assert simulator.simulate(DAY, 50, 8, "test")[1] != simulator.simulate(DAY, 50, 7, "test")[1]


@pytest.mark.filterwarnings("ignore:The default datetime adapter")
def test_event_has_same_fields_as_real_event(run, shipment_db):
    with shipment_db.begin() as c:
        workflow.create(c, 7, "DC-1", {906: 1})
        real = json.loads(c.exec_driver_sql("SELECT payload FROM logistics_outbox").scalar())
    created = next(body for _, body in parsed_events(run[2]) if body and body.get("event_type") == "ORDER_CREATED")
    assert list(created) == [*list(real)[:-1], "simulation_run_id", "lots"]
    assert set(simulator.STATUS_OF) == {workflow.CREATED_EVENT, workflow.CANCELED_EVENT, *workflow.STEPS}
    assert all(simulator.STATUS_OF[event] == status for event, (status, _) in workflow.STEPS.items())


def test_events_of_one_shipment_follow_real_order(run):
    steps, times = defaultdict(list), defaultdict(list)
    for at, shipment, kind, _, _ in run[1]:
        steps[shipment["shipment_id"]].append(kind)
        times[shipment["shipment_id"]].append(at)
    full = [workflow.CREATED_EVENT, *workflow.STEPS]
    assert all(kinds == full[:len(kinds)] or kinds == ["ORDER_CREATED", "ORDER_CANCELED"] for kinds in steps.values())
    assert all(values == sorted(values) for values in times.values())
    assert all(values[1] - values[0] >= simulator.WAIT for key, values in times.items() if steps[key][1:2] == ["PICKING_STARTED"])
    defaults = settings.MINUTES
    assert simulator.WAIT == timedelta(minutes=defaults["wait"][1]) and simulator.DELIVERY == timedelta(minutes=defaults["delivery"][1])


def test_workers_never_do_two_tasks_at_once(run):
    busy = defaultdict(list)
    opened = {}
    for at, shipment, kind, worker, _ in run[1]:
        if kind.endswith("_STARTED"):
            opened[shipment["shipment_id"]] = at
        elif kind in ("PICKING_COMPLETED", "PACKING_COMPLETED"):
            busy[worker].append((opened[shipment["shipment_id"]], at))
    assert busy
    for spans in busy.values():
        spans.sort()
        assert all(first[1] <= second[0] for first, second in zip(spans, spans[1:]))


def test_answers_balance_and_a_backlog_appears(run):
    shipments, events, _, answer = run
    totals = Counter()
    for counts in answer["warehouses"].values():
        totals.update(counts)
    assert totals["ordered"] == answer["shipments"] == 1500
    assert totals["ordered"] - totals["shipped"] - totals["canceled"] == answer["unprocessed"] > 0
    assert sum(row.get("shipped", 0) for row in answer["five_minutes"].values()) == totals["shipped"]


def test_faults_are_added_without_losing_valid_events(run):
    _, events, rows, answer = run
    bodies = [body for _, body in parsed_events(rows)]
    ids = Counter(body["event_id"] for body in bodies if body and not body["event_id"].startswith("broken-"))
    assert len(ids) == len(events)
    assert sum(ids.values()) - len(ids) == answer["messages"]["duplicate"] > 0
    assert len(bodies) - sum(ids.values()) == answer["messages"]["broken"] > 0 and None in bodies
    positions = [body["event_time"] for body in bodies if body and body["event_id"] in ids]
    assert positions != sorted(positions)


def test_state_messages_keep_row_order_and_end_with_final_status(run):
    last, seen = {}, {}
    for topic, key, value in run[2]:
        if topic == simulator.STATE_TOPIC:
            payload = json.loads(value)["payload"]
            assert payload["before"] == last.get(key)
            last[key] = payload["after"]
            seen[key] = json.loads(key)["payload"]["shipment_id"]
            assert set(payload["after"]) == set(simulator.COLUMNS) and payload["after"]["shipment_id"] == seen[key]
    assert Counter(row["status"] for row in last.values()) == run[3]["status"]
    assert len(last) == 1500


def test_verifier_accepts_right_data_and_finds_missing_rows(run):
    _, _, rows, answer = run
    events = {body["event_id"]: body for _, body in parsed_events(rows) if body}
    states = {key: json.loads(value)["payload"]["after"] for topic, key, value in rows if topic == simulator.STATE_TOPIC}
    assert verifier.compare(answer, list(events.values()), list(states.values())) == []
    missing = next(i for i, body in events.items() if not i.startswith("broken-"))
    less = [body for i, body in events.items() if i != missing]
    assert {row[0] for row in verifier.compare(answer, less, list(states.values()))} == {"events", "events_by_type"}


def connector(path):
    return json.loads(path.read_text(encoding="utf-8"))


def test_connector_examples_have_no_secrets_and_match_their_names():
    paths = sorted(set(CONNECTORS.glob("*.example.json")) - {CONNECTORS / "source_delta.example.json"})
    assert len(paths) == 7
    for path in paths:
        body = connector(path)
        assert path.name == f"{body['name']}.example.json"
        for key, value in body["config"].items():
            if re.search(r"password|secret|access\.key|user|uri", key):
                assert re.fullmatch(r"<\w+>|\$\{env:\w+\}", value), (path.name, key)


@pytest.mark.parametrize("name", ["event_logistics_shipment", "cdc_logistics_shipment", "shipment"])
def test_simulation_sinks_differ_only_by_topic_and_place(name):
    suffix = "_bronze_s3_sink" if name == "shipment" else "_mongodb_sink"
    real = json.dumps(connector(CONNECTORS / f"{name}{suffix}.example.json"))
    simulation = json.dumps(connector(CONNECTORS / f"{name}_sim{suffix}.example.json"))
    assert simulation != real and simulation.replace("_sim", "") == real


@pytest.mark.parametrize("suffix", ["", "_sim"])
def test_event_sink_skips_only_bad_messages_and_keeps_one_row_per_event(suffix):
    config = connector(CONNECTORS / f"event_logistics_shipment{suffix}_mongodb_sink.example.json")["config"]
    # none이면 형식이 잘못된 메시지 하나에 멈추고, all이면 DB 오류까지 건너뛴다.
    assert (config["errors.tolerance"], config["mongo.errors.tolerance"]) == ("all", "data")
    assert config["document.id.strategy.partial.value.projection.list"] == "event_id"


def test_state_source_never_sends_admin_columns():
    config = connector(CONNECTORS / "source_delta.example.json")
    assert config["column.exclude.list"] == "umni.shipments.claimed_by,umni.shipments.claimed_until"
    sql = (REPO / "backend/sql/modules/shipment.sql").read_text(encoding="utf-8")
    table = sql[sql.index("CREATE TABLE IF NOT EXISTS shipments"):sql.index("UNIQUE KEY uq_shipments_order")]
    columns = set(re.findall(r"^    (\w+) ", table, re.M)) - {"claimed_by", "claimed_until"}
    assert columns == set(simulator.COLUMNS) - {"simulation_run_id"}
