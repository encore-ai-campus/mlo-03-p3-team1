"""Send ten marked simulation actions through FastAPI and match actual Kafka records."""
import argparse
import json
import os
import time
import urllib.request
from datetime import datetime, timezone
from uuid import uuid4

from kafka import KafkaConsumer

TOPIC = "event_shop_customer_behavior_sim"


def demo_events(product_id, category_id, run_id):
    events = []
    for source in ("banner", "search", "category"):
        session_id, anonymous_id = str(uuid4()), str(uuid4())
        common = {"schema_version": 1, "session_id": session_id, "anonymous_id": anonymous_id,
                  "data_source": "simulation", "simulation_run_id": run_id,
                  "region_id": 2, "region_source": "generated", "region_is_generated": True}
        if source == "banner":
            common.update(banner_id="heatwave_care", banner_name="폭염 대비 뷰티")
            first = {"event_type": "BANNER_CLICKED", "entry_source": source}
        elif source == "search":
            first = {"event_type": "SEARCH_PERFORMED", "entry_source": source,
                     "search_request_id": str(uuid4()), "query_length": 3, "result_count": 1,
                     "page": 1, "search_action": "initial"}
        else:
            first = {"event_type": "CATEGORY_VIEWED", "entry_source": source,
                     "category_id": category_id, "result_count": 1}
        actions = [first, {"event_type": "PRODUCT_VIEWED", "entry_source": source, "product_id": product_id},
                   {"event_type": "CART_ITEM_ADDED", "entry_source": "product_detail", "product_id": product_id,
                    "quantity": 1, "cart_scope": "guest"}]
        if source == "category":
            actions.append({"event_type": "ORDER_COMPLETED", "entry_source": "cart", "order_id": "sim_" + run_id[:8],
                            "items": [{"product_id": product_id, "quantity": 1}]})
        for action in actions:
            events.append({**common, **action, "event_id": str(uuid4()),
                           "event_time": datetime.now(timezone.utc).isoformat()})
    return events


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", default=os.getenv("KAFKA_BOOTSTRAP_SERVERS"))
    parser.add_argument("--api-url", required=True, help="Origin of this project's FastAPI/website")
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--category-id", type=int, required=True)
    parser.add_argument("--timeout", type=int, default=30)
    args = parser.parse_args()
    if not args.bootstrap:
        parser.error("--bootstrap or KAFKA_BOOTSTRAP_SERVERS is required")
    run_id = str(uuid4())
    group = "shop_behavior_verify_sim_" + run_id[:8]
    consumer = KafkaConsumer(bootstrap_servers=args.bootstrap.split(","), group_id=group,
        auto_offset_reset="latest", enable_auto_commit=False, allow_auto_create_topics=False,
        key_deserializer=lambda value: value.decode("utf-8"), value_deserializer=lambda value: json.loads(value),
        request_timeout_ms=10000, session_timeout_ms=6000)
    try:
        consumer.subscribe([TOPIC])
        deadline = time.monotonic() + args.timeout
        while not consumer.assignment() and time.monotonic() < deadline:
            consumer.poll(timeout_ms=500)
        if not consumer.assignment():
            raise RuntimeError("Verifier consumer did not receive an assignment")
        consumer.seek_to_end()
        for partition in consumer.assignment():
            consumer.position(partition)
        events = demo_events(args.product_id, args.category_id, run_id)
        request = urllib.request.Request(args.api_url.rstrip("/") + "/api/v1/user/auth/behavior",
            data=json.dumps({"events": events}).encode("utf-8"), method="POST",
            headers={"Content-Type": "application/json", "X-Omni-Request": "1"})
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)["data"]
        if result.get("stage") != "kafka" or not result.get("kafka_published"):
            raise RuntimeError("API did not confirm Kafka delivery")
        expected = {event["event_id"]: event for event in events}
        metadata = {record["event_id"]: record for record in result["records"]}
        seen = set()
        deadline = time.monotonic() + args.timeout
        while len(seen) < len(expected) and time.monotonic() < deadline:
            for records in consumer.poll(timeout_ms=500).values():
                for record in records:
                    event_id = record.value.get("event_id")
                    if event_id not in expected:
                        continue
                    event, ack = expected[event_id], metadata[event_id]
                    if (record.topic, record.partition, record.offset, record.key) != (ack["topic"], ack["partition"], ack["offset"], event["session_id"]):
                        raise RuntimeError("Consumer record did not match broker ack metadata")
                    if record.value.get("data_source") != "simulation" or record.value.get("region_is_generated") is not True:
                        raise RuntimeError("Generated data lost its provenance marker")
                    seen.add(event_id)
                    print(json.dumps({"event_id": event_id, "event_type": record.value["event_type"],
                        "topic": record.topic, "partition": record.partition, "offset": record.offset,
                        "key": record.key, "region_is_generated": True}))
        if seen != set(expected):
            raise RuntimeError(f"Received {len(seen)}/{len(expected)} expected events")
        consumer.commit()
        print(json.dumps({"run_id": run_id, "group_id": group, "topic": TOPIC, "verified": len(seen),
                          "source": "FastAPI broker ack -> Kafka consumer", "business_data_changed": False}))
    finally:
        consumer.close()


if __name__ == "__main__":
    main()
