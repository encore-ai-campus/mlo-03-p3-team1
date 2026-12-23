"""Kafka 메시지를 읽어 MongoDB에 저장하는 워커. backend/에서 python -m app.consumers.kafka_to_mongo 로 실행한다.

모든 메시지를 저장하거나 실패 컬렉션에 보관한 뒤에만 오프셋을 커밋한다. 연결 장애 같은 오류가 나면 커밋하지 않고 종료하며, 재시작하면 같은 메시지부터 다시 읽는다.
"""

import json
import logging
import os
import signal
from datetime import datetime, timezone
from pathlib import Path

import bson
from bson.errors import BSONError
from confluent_kafka import TIMESTAMP_NOT_AVAILABLE, Consumer, KafkaException, TopicPartition
from dotenv import load_dotenv
from pymongo import MongoClient
from pymongo.errors import BulkWriteError, OperationFailure, PyMongoError

logger = logging.getLogger("kafka_to_mongo")

BATCH_SIZE = 500
POLL_SECONDS = 1.0
DUPLICATE_KEY = 11000
# 다시 시도해도 같은 결과가 나오는 문서 자체의 오류. 목록에 없는 오류는 재시도 대상으로 본다.
PERMANENT_ERRORS = {
    2,      # BadValue
    15,     # Overflow (중첩이 너무 깊음)
    22,     # InvalidBSON
    52,     # DollarPrefixedFieldName
    57,     # DottedFieldName
    121,    # DocumentValidationFailure
    10334,  # BSONObjectTooLarge
}
REQUIRED_SETTINGS = (
    "KAFKA_BOOTSTRAP_SERVERS", "KAFKA_TOPICS", "KAFKA_GROUP_ID",
    "MONGO_HOST", "MONGO_USER", "MONGO_PASSWORD", "MONGO_DB", "MONGO_COLLECTION",
)


def load_settings():
    settings = {name: os.getenv(name, "").strip() for name in REQUIRED_SETTINGS}
    missing = [name for name, value in settings.items() if not value]
    if missing:
        raise ValueError("환경변수가 비어 있습니다: " + ", ".join(missing))
    settings["KAFKA_TOPICS"] = [topic.strip() for topic in settings["KAFKA_TOPICS"].split(",") if topic.strip()]
    settings["MONGO_PORT"] = int(os.getenv("MONGO_PORT") or "27017")
    settings["MONGO_AUTH_SOURCE"] = os.getenv("MONGO_AUTH_SOURCE") or "admin"
    return settings


def kafka_config(settings):
    return {
        "bootstrap.servers": settings["KAFKA_BOOTSTRAP_SERVERS"],
        "group.id": settings["KAFKA_GROUP_ID"],
        "enable.auto.commit": False,
        # 커밋 기록이 없는 그룹은 토픽에 남아 있는 가장 오래된 메시지부터 읽는다.
        "auto.offset.reset": "earliest",
        "error_cb": lambda error: logger.warning("Kafka 연결 문제: %s", error),
    }


def decode_text(raw):
    if not isinstance(raw, bytes):
        return raw
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        return raw


def decode_value(raw):
    """JSON이면 객체로, 아니면 문자열로, UTF-8도 아니면 바이트 그대로 돌려준다."""
    text = decode_text(raw)
    if not isinstance(text, str):
        return text
    try:
        value = json.loads(text)
        bson.encode({"value": value})
    except (ValueError, OverflowError, RecursionError, BSONError):
        return text
    return value


def to_document(message):
    # 메시지 형식이 정해지면 이 함수에서 검증하고 필요한 필드로 변환한다.
    timestamp_type, timestamp_ms = message.timestamp()
    has_timestamp = timestamp_type != TIMESTAMP_NOT_AVAILABLE
    return {
        # 같은 메시지를 다시 읽어도 한 번만 저장되도록 Kafka 위치를 _id로 쓴다.
        "_id": f"{message.topic()}:{message.partition()}:{message.offset()}",
        "topic": message.topic(),
        "partition": message.partition(),
        "offset": message.offset(),
        "key": decode_text(message.key()),
        "headers": [{"key": key, "value": decode_text(value)} for key, value in message.headers() or []],
        "value": decode_value(message.value()),
        "kafka_timestamp": datetime.fromtimestamp(timestamp_ms / 1000, timezone.utc) if has_timestamp else None,
        "consumed_at": datetime.now(timezone.utc),
    }


def same_message(stored, document):
    """토픽을 다시 만들면 오프셋이 0부터 시작하므로, _id뿐 아니라 내용과 발행 시각까지 비교한다."""
    fields = ("key", "headers", "value", "kafka_timestamp")
    return all(bson.encode({"v": stored.get(field)}) == bson.encode({"v": document[field]}) for field in fields)


def insert_documents(collection, documents):
    """저장한 뒤 (이미 저장돼 있던 건수, 영구적으로 저장할 수 없는 {_id: 사유})를 돌려준다.

    다시 시도하면 해결될 수 있는 오류는 그대로 발생시킨다.
    """
    try:
        collection.insert_many(documents, ordered=False)
        return 0, {}
    except BulkWriteError as error:
        if error.details["writeConcernErrors"]:
            raise
        write_errors = error.details["writeErrors"]
        if any(e["code"] != DUPLICATE_KEY and e["code"] not in PERMANENT_ERRORS for e in write_errors):
            raise
    except OperationFailure as error:
        if error.code not in PERMANENT_ERRORS:
            raise
        if len(documents) > 1:
            # 문서 하나 때문에 요청 전체가 거부됐으므로 하나씩 저장해 문제의 문서만 가려낸다.
            results = [insert_documents(collection, [document]) for document in documents]
            return sum(skipped for skipped, _ in results), {k: v for _, failed in results for k, v in failed.items()}
        write_errors = [{"index": 0, "code": error.code, "errmsg": str(error)}]

    skipped, rejected = 0, {}
    for write_error in write_errors:
        document = documents[write_error["index"]]
        if write_error["code"] == DUPLICATE_KEY:
            stored = collection.find_one({"_id": document["_id"]})
            if stored and same_message(stored, document):
                skipped += 1
                continue
        rejected[document["_id"]] = f"{write_error['code']}: {write_error.get('errmsg', '')}"[:1000]
    return skipped, rejected


def quarantine(failed_collection, message, reason):
    """저장할 수 없는 메시지를 변환하지 않은 원본 그대로 보관한다. 다시 읽어도 한 건만 남는다."""
    _, timestamp_ms = message.timestamp()
    failed_id = f"{message.topic()}:{message.partition()}:{message.offset()}:{timestamp_ms}"
    failed_collection.replace_one({"_id": failed_id}, {
        "topic": message.topic(),
        "partition": message.partition(),
        "offset": message.offset(),
        "kafka_timestamp_ms": timestamp_ms,
        "key": message.key(),
        "headers": [{"key": key, "value": value} for key, value in message.headers() or []],
        "value": message.value(),
        "reason": reason,
        "failed_at": datetime.now(timezone.utc),
    }, upsert=True)
    logger.error("저장할 수 없는 메시지를 %s에 보관: %s, 사유 %s", failed_collection.name, failed_id, reason)


def save_messages(collection, failed_collection, messages):
    """모든 메시지를 저장하거나 보관한다. (저장, 중복, 보관) 건수를 돌려준다."""
    documents, sources, failures = [], {}, []
    for message in messages:
        try:
            document = to_document(message)
        except (ValueError, OverflowError, OSError) as error:
            failures.append((message, f"변환 실패: {type(error).__name__}: {error}"))
            continue
        documents.append(document)
        sources[document["_id"]] = message
    skipped, rejected = insert_documents(collection, documents) if documents else (0, {})
    failures += [(sources[document_id], reason) for document_id, reason in rejected.items()]
    for message, reason in failures:
        quarantine(failed_collection, message, reason)
    return len(messages) - skipped - len(failures), skipped, len(failures)


def process_batch(consumer, collection, failed_collection, messages):
    valid = [message for message in messages if message.error() is None]
    if valid:
        # 저장이나 보관 중 하나라도 확인되지 않으면 예외가 발생해 아래 커밋까지 가지 않는다.
        counts = save_messages(collection, failed_collection, valid)
        next_offsets = {}
        for message in valid:
            partition = (message.topic(), message.partition())
            next_offsets[partition] = max(next_offsets.get(partition, 0), message.offset() + 1)
        committed = consumer.commit(
            offsets=[TopicPartition(topic, partition, offset) for (topic, partition), offset in next_offsets.items()],
            asynchronous=False,
        )
        for partition in committed:
            if partition.error:
                raise KafkaException(partition.error)
        logger.info("저장 %d건, 중복 건너뜀 %d건, 실패 보관 %d건", *counts)
    for message in messages:
        if message.error() is not None:
            raise KafkaException(message.error())


def run(consumer, collection, failed_collection, topics, should_stop):
    try:
        consumer.subscribe(topics, on_assign=lambda _, partitions: logger.info(
            "파티션 할당: %s", ", ".join(f"{p.topic}[{p.partition}]" for p in partitions) or "없음"))
        while not should_stop():
            messages = consumer.consume(num_messages=BATCH_SIZE, timeout=POLL_SECONDS)
            if messages:
                process_batch(consumer, collection, failed_collection, messages)
    finally:
        consumer.close()


def main():
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    stopping = False

    def request_stop(*_):
        nonlocal stopping
        stopping = True

    signal.signal(signal.SIGINT, request_stop)
    signal.signal(signal.SIGTERM, request_stop)
    try:
        settings = load_settings()
        with MongoClient(
            settings["MONGO_HOST"], settings["MONGO_PORT"],
            username=settings["MONGO_USER"], password=settings["MONGO_PASSWORD"],
            authSource=settings["MONGO_AUTH_SOURCE"], serverSelectionTimeoutMS=5000,
        ) as client:
            client.admin.command("ping")
            logger.info("MongoDB 연결 확인, Kafka 구독 시작: %s", ", ".join(settings["KAFKA_TOPICS"]))
            database = client[settings["MONGO_DB"]]
            run(
                Consumer(kafka_config(settings)),
                database[settings["MONGO_COLLECTION"]], database[settings["MONGO_COLLECTION"] + "_failed"],
                settings["KAFKA_TOPICS"], lambda: stopping,
            )
    except (ValueError, KafkaException, PyMongoError) as error:
        logger.error("컨슈머를 종료합니다: %s: %s", type(error).__name__, error)
        return 1
    logger.info("컨슈머를 정상 종료했습니다.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
