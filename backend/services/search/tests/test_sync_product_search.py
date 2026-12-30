import json
from contextlib import nullcontext
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from scripts import sync_product_search as sync


def test_backfill_writes_only_missing_ids_and_accepts_concurrent_creation(monkeypatch):
    connection = Mock()
    engine = Mock()
    engine.connect.return_value = nullcontext(connection)
    monkeypatch.setattr(sync, "read_documents", lambda _, ids: [{"product_id": number} for number in ids])
    send = Mock(side_effect=[
        {"docs": [{"_id": "12", "found": False}]},
        {"items": [{"create": {
            "_id": "12", "status": 409, "error": {"type": "version_conflict_engine_exception"},
        }}]},
    ])

    assert sync.backfill(send, "/products", engine, 12, True) == (1, 1, 0, [12])
    assert send.call_args_list[0].args == ("POST", "/products/_mget?_source=false", {"ids": ["12"]})
    assert [json.loads(line) for line in send.call_args.args[2].splitlines()] == [
        {"create": {"_id": "12"}}, {"product_id": 12},
    ]


def test_cdc_rebuilds_from_current_product_before_committing(monkeypatch):
    engine = Mock()
    engine.connect.return_value = nullcontext(Mock())
    current_document = {"product_id": 12, "product_name": "Current name"}
    monkeypatch.setattr(sync, "read_documents", lambda _, ids: [current_document])
    message = SimpleNamespace(
        value=b'{"payload":{"op":"u","after":{"product_id":12,"product_name":"Old name"}}}',
        topic=sync.PRODUCT_CDC_TOPIC, partition=0, offset=1,
    )

    assert sync.PRODUCT_CDC_TOPIC == "cdc_shop_product"

    class Consumer:
        def __iter__(self):
            return iter([message])

    consumer = Consumer()
    consumer.commit = Mock()
    send = Mock(return_value={"items": [{"index": {"_id": "12", "status": 200}}]})
    sync.sync_changes(consumer, send, "/products", engine)
    assert json.loads(send.call_args.args[2].splitlines()[1]) == current_document
    consumer.commit.assert_called_once()

    consumer.commit.reset_mock()
    send.return_value = {"items": [{"index": {"_id": "12", "status": 400}}]}
    with pytest.raises(ValueError, match="offset 1"):
        sync.sync_changes(consumer, send, "/products", engine)
    consumer.commit.assert_not_called()
