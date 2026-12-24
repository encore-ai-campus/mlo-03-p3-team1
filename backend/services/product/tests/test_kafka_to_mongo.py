# Kafka는 librdkafka 내장 모의 브로커로, MongoDB는 가짜 컬렉션으로 대신해 검증한다.
import time

import pytest
from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from pymongo.errors import AutoReconnect, BulkWriteError, OperationFailure

from services.product.consumers import kafka_to_mongo as worker


class FakeCollection:
    name = "events_failed"

    def __init__(self, error=None, unique=None):
        self.documents = {}
        self.error = error
        # 고유 인덱스를 흉내 낼 value 필드 이름
        self.unique = unique

    def insert_many(self, documents, ordered):
        assert ordered is False
        if self.error:
            raise self.error
        errors = []
        for index, document in enumerate(documents):
            if document["_id"] in self.documents:
                errors.append({"index": index, "code": 11000})
            elif self.unique and any(d["value"][self.unique] == document["value"][self.unique]
                                     for d in self.documents.values()):
                errors.append({"index": index, "code": 11000, "errmsg": "duplicate " + self.unique})
            elif isinstance(document["value"], dict) and document["value"].get("invalid"):
                errors.append({"index": index, "code": 121, "errmsg": "Document failed validation"})
            else:
                self.documents[document["_id"]] = document
        if errors:
            raise BulkWriteError({"writeErrors": errors, "writeConcernErrors": []})

    def find_one(self, query):
        return self.documents.get(query["_id"])

    def replace_one(self, query, document, upsert):
        assert upsert is True
        if self.error:
            raise self.error
        self.documents[query["_id"]] = document


class FakeMessage:
    def __init__(self, value=b"{}", offset=0, partition=0, error=None, timestamp=1_700_000_000_123):
        self._value, self._offset, self._partition, self._error = value, offset, partition, error
        self._timestamp = timestamp

    def error(self):
        return self._error

    def topic(self):
        return "events"

    def partition(self):
        return self._partition

    def offset(self):
        return self._offset

    def key(self):
        return b"k1"

    def value(self):
        return self._value

    def headers(self):
        return [("source", b"test")]

    def timestamp(self):
        return (1, self._timestamp)


class FakeConsumer:
    def __init__(self):
        self.commits = []

    def commit(self, offsets, asynchronous):
        assert asynchronous is False
        self.commits.append({(o.topic, o.partition): o.offset for o in offsets})
        return offsets


@pytest.mark.parametrize(("raw", "expected"), [
    (None, None),
    ('{"상품": 1}'.encode(), {"상품": 1}),
    (b"plain text", "plain text"),
    (b"\xff\xfe", b"\xff\xfe"),
    # JSON으로는 읽히지만 BSON으로 저장할 수 없는 값은 원문 문자열로 남긴다.
    (b'{"n": 99999999999999999999}', '{"n": 99999999999999999999}'),
    (b'{"a\\u0000b": 1}', '{"a\\u0000b": 1}'),
    (b'"\\ud800"', '"\\ud800"'),
])
def test_decode_value(raw, expected):
    assert worker.decode_value(raw) == expected


def test_document_keeps_kafka_metadata():
    document = worker.to_document(FakeMessage(b'{"a": 1}', offset=7, partition=2))
    assert document["_id"] == "events:2:7"
    assert document["key"] == "k1"
    assert document["value"] == {"a": 1}
    assert document["headers"] == [{"key": "source", "value": "test"}]
    assert document["kafka_timestamp"].isoformat() == "2023-11-14T22:13:20.123000+00:00"


def test_commits_next_offset_per_partition_after_save():
    consumer, collection = FakeConsumer(), FakeCollection()
    messages = [FakeMessage(offset=3), FakeMessage(offset=4), FakeMessage(offset=9, partition=1)]
    worker.process_batch(consumer, collection, FakeCollection(), messages)
    assert len(collection.documents) == 3
    assert consumer.commits == [{("events", 0): 5, ("events", 1): 10}]


def test_redelivered_messages_are_not_duplicated():
    consumer, collection = FakeConsumer(), FakeCollection()
    worker.process_batch(consumer, collection, FakeCollection(), [FakeMessage(offset=0)])
    worker.process_batch(consumer, collection, FakeCollection(), [FakeMessage(offset=0), FakeMessage(offset=1)])
    assert len(collection.documents) == 2
    assert consumer.commits[-1] == {("events", 0): 2}


@pytest.mark.parametrize("error", [
    AutoReconnect("down"),
    # 권한 오류와 알 수 없는 문서 오류는 보관하지 않고 다시 시도한다.
    OperationFailure("not authorized", 13),
    BulkWriteError({"writeErrors": [{"index": 0, "code": 99999}], "writeConcernErrors": []}),
    BulkWriteError({"writeErrors": [{"index": 0, "code": 11000}], "writeConcernErrors": [{"code": 64}]}),
])
def test_failed_save_does_not_commit(error):
    consumer = FakeConsumer()
    with pytest.raises(type(error)):
        worker.process_batch(consumer, FakeCollection(error), FakeCollection(), [FakeMessage()])
    assert consumer.commits == []


def test_republished_message_blocked_by_unique_index_is_quarantined():
    consumer, collection, failed = FakeConsumer(), FakeCollection(unique="product_id"), FakeCollection()
    worker.process_batch(consumer, collection, failed, [FakeMessage(b'{"product_id": 1}', offset=0)])
    worker.process_batch(consumer, collection, failed, [FakeMessage(b'{"product_id": 1, "name": "new"}', offset=1)])
    assert list(collection.documents) == ["events:0:0"]
    [saved] = failed.documents.values()
    assert saved["offset"] == 1 and saved["value"] == b'{"product_id": 1, "name": "new"}'
    assert saved["reason"].startswith("11000")
    assert consumer.commits[-1] == {("events", 0): 2}


@pytest.mark.parametrize("message", [
    FakeMessage(b'{"a": 2}', offset=0),
    FakeMessage(b'{"a": 1}', offset=0, timestamp=1_700_000_999_000),
])
def test_same_offset_of_recreated_topic_is_not_treated_as_duplicate(message):
    consumer, collection, failed = FakeConsumer(), FakeCollection(), FakeCollection()
    worker.process_batch(consumer, collection, failed, [FakeMessage(b'{"a": 1}', offset=0)])
    worker.process_batch(consumer, collection, failed, [message])
    assert [d["value"] for d in failed.documents.values()] == [message.value()]


def test_invalid_message_is_quarantined_and_next_messages_continue():
    consumer, collection, failed = FakeConsumer(), FakeCollection(), FakeCollection()
    batch = [FakeMessage(offset=0), FakeMessage(b'{"invalid": 1}', offset=1), FakeMessage(offset=2)]
    worker.process_batch(consumer, collection, failed, batch)
    worker.process_batch(consumer, collection, failed, batch)
    assert sorted(collection.documents) == ["events:0:0", "events:0:2"]
    [saved] = failed.documents.values()
    assert (saved["topic"], saved["partition"], saved["offset"]) == ("events", 0, 1)
    assert saved["key"] == b"k1" and saved["value"] == b'{"invalid": 1}'
    assert saved["headers"] == [{"key": "source", "value": b"test"}]
    assert consumer.commits == [{("events", 0): 3}] * 2


def test_unconvertible_message_is_quarantined():
    consumer, collection, failed = FakeConsumer(), FakeCollection(), FakeCollection()
    worker.process_batch(consumer, collection, failed, [FakeMessage(offset=0, timestamp=10**17), FakeMessage(offset=1)])
    assert list(collection.documents) == ["events:0:1"]
    assert next(iter(failed.documents.values()))["reason"].startswith("변환 실패")


def test_whole_request_rejection_isolates_only_the_bad_document():
    class RejectingCollection(FakeCollection):
        def insert_many(self, documents, ordered):
            if any(d["value"] == {"deep": 1} for d in documents):
                raise OperationFailure("nested too deep", 15)
            super().insert_many(documents, ordered)

    consumer, collection, failed = FakeConsumer(), RejectingCollection(), FakeCollection()
    worker.process_batch(consumer, collection, failed,
                         [FakeMessage(offset=0), FakeMessage(b'{"deep": 1}', offset=1), FakeMessage(offset=2)])
    assert sorted(collection.documents) == ["events:0:0", "events:0:2"]
    assert [d["offset"] for d in failed.documents.values()] == [1]


def test_failed_quarantine_does_not_commit():
    consumer = FakeConsumer()
    with pytest.raises(AutoReconnect):
        worker.process_batch(consumer, FakeCollection(), FakeCollection(AutoReconnect("down")),
                             [FakeMessage(b'{"invalid": 1}')])
    assert consumer.commits == []


def test_kafka_error_is_raised_after_saving_good_messages():
    consumer, collection = FakeConsumer(), FakeCollection()
    with pytest.raises(KafkaException):
        worker.process_batch(consumer, collection, FakeCollection(), [FakeMessage(), FakeMessage(error="broken")])
    assert len(collection.documents) == 1
    assert consumer.commits == [{("events", 0): 1}]


def test_missing_settings_are_reported(monkeypatch):
    for name in worker.REQUIRED_SETTINGS:
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setenv("MONGO_HOST", "db.example")
    with pytest.raises(ValueError, match="KAFKA_BOOTSTRAP_SERVERS") as error:
        worker.load_settings()
    assert "MONGO_HOST" not in str(error.value)


def test_end_to_end_with_mock_broker(monkeypatch):
    producer = Producer({"bootstrap.servers": "unused", "test.mock.num.brokers": 1})
    broker = next(iter(producer.list_topics(timeout=10).brokers.values()))
    for number in range(5):
        producer.produce("events", f'{{"number": {number}}}'.encode())
    assert producer.flush(10) == 0
    for name in worker.REQUIRED_SETTINGS:
        monkeypatch.setenv(name, "test")
    monkeypatch.setenv("KAFKA_BOOTSTRAP_SERVERS", f"{broker.host}:{broker.port}")
    monkeypatch.setenv("KAFKA_TOPICS", "events")
    settings = worker.load_settings()

    collection = FakeCollection()
    deadline = time.monotonic() + 30
    consumer = Consumer(worker.kafka_config(settings))
    worker.run(consumer, collection, FakeCollection(), settings["KAFKA_TOPICS"],
               lambda: len(collection.documents) == 5 or time.monotonic() > deadline)
    assert sorted(d["value"]["number"] for d in collection.documents.values()) == list(range(5))

    checker = Consumer(worker.kafka_config(settings))
    try:
        partitions = [TopicPartition("events", p) for p in producer.list_topics("events", 10).topics["events"].partitions]
        committed = checker.committed(partitions, timeout=10)
    finally:
        checker.close()
    assert sum(p.offset for p in committed if p.offset > 0) == 5
