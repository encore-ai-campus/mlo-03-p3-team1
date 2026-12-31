# 주문 이벤트 커넥터 설정(infra/kafka_connect/shop_order)을 검사합니다.
import json
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
CONNECT = REPO / "infra/kafka_connect"
# 운영 중인 출고 이벤트 Source와 달라야 하는 값. 접속 정보가 자리표시자인지도 이 비교로 함께 확인한다.
CHANGED = {
    "database.server.id": "<unique_server_id_order_event>",
    "topic.prefix": "order_event",
    "table.include.list": "umni.shop_outbox",
    "schema.history.internal.kafka.topic": "schema-history.order_event",
    "transforms.outbox.route.topic.replacement": "event_shop_${routedByValue}",
    "predicates.isOutbox.pattern": r"order_event\.umni\.shop_outbox",
}


def connector(path):
    return json.loads((CONNECT / path).read_text(encoding="utf-8"))


def test_source_differs_from_shipment_source_only_where_agreed():
    shipment = connector("shipment/event_logistics_shipment_source.example.json")
    order = connector("shop_order/event_shop_order_source.example.json")
    assert order["name"] == "event_shop_order_source"
    assert order["config"] == {**shipment["config"], **CHANGED}


def test_topic_is_listed_in_convention():
    assert "`event_shop_order`" in (REPO / "docs/kafka_topic_convention.md").read_text(encoding="utf-8")
