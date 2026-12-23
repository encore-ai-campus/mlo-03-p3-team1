# Kafka는 librdkafka 내장 모의 브로커로, MongoDB는 가짜 컬렉션으로 대신해 검증한다.
import time

import pytest
from confluent_kafka import Consumer, KafkaException, Producer, TopicPartition
from pymongo.errors import AutoReconnect, BulkWriteError

from app.consumers import kafka_to_mongo as worker


class FakeCollection:
    def __init__(self, error=None):
        self.documents = {}
        self.error = error

    def insert_many(self, documents, ordered):
        assert ordered is False
        if self.error:
            raise self.error
        errors = []
        for index, document in enumerate(documents):
            if document["_id"] in self.documents:
                errors.append({"index": index, "code": 11000})
            else:
                self.documents[document["_id"]] = document
        if errors:
            raise BulkWriteError({"writeErrors": errors, "writeConcernErrors": []})


class FakeMessage:
    def __init__(self, value=b"{}", offset=0, partition=0, error=None):
        self._value, self._offset, self._partition, self._error = value, offset, partition, error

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
        return (1, 1_700_000_000_123)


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
    worker.process_batch(consumer, collection, messages)
    assert len(collection.documents) == 3
    assert consumer.commits == [{("events", 0): 5, ("events", 1): 10}]


def test_redelivered_messages_are_not_duplicated():
    consumer, collection = FakeConsumer(), FakeCollection()
    worker.process_batch(consumer, collection, [FakeMessage(offset=0)])
    worker.process_batch(consumer, collection, [FakeMessage(offset=0), FakeMessage(offset=1)])
    assert len(collection.documents) == 2
    assert consumer.commits[-1] == {("events", 0): 2}


@pytest.mark.parametrize("error", [
    AutoReconnect("down"),
    BulkWriteError({"writeErrors": [{"index": 0, "code": 121}], "writeConcernErrors": []}),
    BulkWriteError({"writeErrors": [{"index": 0, "code": 11000}], "writeConcernErrors": [{"code": 64}]}),
])
def test_failed_save_does_not_commit(error):
    consumer = FakeConsumer()
    with pytest.raises(type(error)):
        worker.process_batch(consumer, FakeCollection(error), [FakeMessage()])
    assert consumer.commits == []


def test_kafka_error_is_raised_after_saving_good_messages():
    consumer, collection = FakeConsumer(), FakeCollection()
    with pytest.raises(KafkaException):
        worker.process_batch(consumer, collection, [FakeMessage(), FakeMessage(error="broken")])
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
    worker.run(consumer, collection, settings["KAFKA_TOPICS"],
               lambda: len(collection.documents) == 5 or time.monotonic() > deadline)
    assert sorted(d["value"]["number"] for d in collection.documents.values()) == list(range(5))

    checker = Consumer(worker.kafka_config(settings))
    try:
        partitions = [TopicPartition("events", p) for p in producer.list_topics("events", 10).topics["events"].partitions]
        committed = checker.committed(partitions, timeout=10)
    finally:
        checker.close()
    assert sum(p.offset for p in committed if p.offset > 0) == 5
