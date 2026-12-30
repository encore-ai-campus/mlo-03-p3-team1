import json
from types import SimpleNamespace

import pytest
from kafka import TopicPartition

from services.inventory.inventory_projection_worker import TOPIC, changed_products, resume_offsets


def event(product_id, partition, offset, tombstone=False):
    key = json.dumps({"schema": {}, "payload": {"product_id": product_id}}).encode()
    return SimpleNamespace(topic=TOPIC, partition=partition, offset=offset, key=key,
                           value=None if tombstone else b"event")


def test_cdc_deduplicates_product_ids_across_transfer_partitions():
    assert changed_products([event(8, 0, 12), event(8, 1, 15), event(9, 1, 16),
                             event(None, 1, 17, tombstone=True)]) == [8, 9]
    with pytest.raises(ValueError, match="offset 18"):
        changed_products([event(None, 1, 18)])


def test_checkpoint_requires_a_complete_baseline_and_retained_offsets():
    p0, p1 = TopicPartition(TOPIC, 0), TopicPartition(TOPIC, 1)
    start = {p0: 7, p1: 5}
    end = {p0: 20, p1: 25}
    state = {"baseline_complete": True, "offsets": {"0": 12, "1": 15}}
    assert resume_offsets(state, start, end, rebuild=False) == {p0: 12, p1: 15}
    assert resume_offsets(state, start, end, rebuild=True) is None
    assert resume_offsets(state, {p0: 13, p1: 5}, end, rebuild=False) is None
    assert resume_offsets(state, {p0: 7}, {p0: 20}, rebuild=False) is None
    assert resume_offsets({**state, "baseline_complete": False}, start, end, rebuild=False) is None
