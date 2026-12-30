import json
from unittest.mock import Mock

import pytest

from pipeline.warehouse_bronze.archive import TOPICS, archive_record, run


def record(value=b'{"op":"c"}'):
    return Mock(
        topic=lambda: TOPICS[0], partition=lambda: 2, offset=lambda: 8,
        timestamp=lambda: (1, 1234), key=lambda: b"\x00",
        value=lambda: value, headers=lambda: [("source", b"\xff"), ("source", None)],
        error=lambda: None,
    )


def test_replay_uses_same_object_and_preserves_tombstone():
    client = Mock()
    message = record(None)
    archive_record(client, "bronze", message)
    archive_record(client, "bronze", message)
    first, second = [call.kwargs for call in client.put_object.call_args_list]
    assert first == second
    assert first["Key"].endswith("partition=2/offset=00000000000000000008.json")
    stored = json.loads(first["Body"])
    assert stored["key_base64"] == "AA=="
    assert stored["value_base64"] is None
    assert stored["headers_base64"] == [["source", "/w=="], ["source", None]]


def test_sink_failure_does_not_commit():
    client = Mock()
    client.put_object.side_effect = OSError
    consumer = Mock()
    consumer.poll.return_value = record()
    with pytest.raises(OSError):
        run(consumer, client, "bronze")
    consumer.commit.assert_not_called()


def test_commit_follows_successful_put():
    calls = Mock()
    message = record()
    calls.consumer.poll.side_effect = [message, KeyboardInterrupt]
    calls.consumer.commit.return_value = []
    with pytest.raises(KeyboardInterrupt):
        run(calls.consumer, calls.client, "bronze")
    methods = [call[0] for call in calls.mock_calls]
    assert methods.index("client.put_object") < methods.index("consumer.commit")
    calls.consumer.commit.assert_called_once_with(message=message, asynchronous=False)
