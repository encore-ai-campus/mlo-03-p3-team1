"""Inspect registered behavior topics; --create creates missing topics, never deletes or alters."""
import argparse
import json
import os

from kafka import KafkaAdminClient
from kafka.admin import ConfigResource, ConfigResourceType, NewTopic

TOPICS = ("event_shop_customer_behavior", "event_shop_customer_behavior_sim")
RETENTION_MS = "604800000"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--bootstrap", default=os.getenv("KAFKA_BOOTSTRAP_SERVERS"))
    parser.add_argument("--create", action="store_true")
    args = parser.parse_args()
    if not args.bootstrap:
        parser.error("--bootstrap or KAFKA_BOOTSTRAP_SERVERS is required")
    admin = KafkaAdminClient(bootstrap_servers=args.bootstrap.split(","), client_id="shop_behavior_topic_admin",
                             request_timeout_ms=10000, api_version_auto_timeout_ms=5000)
    try:
        existing = set(admin.list_topics())
        missing = [topic for topic in TOPICS if topic not in existing]
        if missing and args.create:
            admin.create_topics([NewTopic(topic, num_partitions=3, replication_factor=1,
                topic_configs={"retention.ms": RETENTION_MS, "cleanup.policy": "delete"}) for topic in missing])
        elif missing:
            raise RuntimeError("Missing topics: " + ", ".join(missing))
        descriptions = admin.describe_topics(list(TOPICS))
        configs = {}
        for response in admin.describe_configs([ConfigResource(ConfigResourceType.TOPIC, topic) for topic in TOPICS]):
            for resource in response.resources:
                error, message, _, name, entries = resource
                if error:
                    raise RuntimeError(f"Cannot inspect topic config: {name}, code={error}")
                configs[name] = {entry[0]: entry[1] for entry in entries}
        for description in descriptions:
            name, partitions = description["topic"], description["partitions"]
            if len(partitions) != 3 or any(len(partition["replicas"]) != 1 for partition in partitions):
                raise RuntimeError("Unexpected partition or replication setting: " + name)
            if configs[name].get("retention.ms") != RETENTION_MS:
                raise RuntimeError("Unexpected retention: " + name)
            print(json.dumps({"topic": name, "partitions": len(partitions), "replication_factor": 1,
                              "retention_ms": configs[name]["retention.ms"], "status": "verified"}))
    finally:
        admin.close()


if __name__ == "__main__":
    main()
