import json
import unittest

from lot_cdc import row_from_event, stock_status


class LotCdcTest(unittest.TestCase):
    def test_snapshot_and_tombstone(self):
        self.assertEqual(row_from_event(None, None), (None, None))
        payload = {"payload": {"op": "r", "after": {"product_id": 22}}}
        self.assertEqual(row_from_event(json.dumps(payload), None), ("r", {"product_id": 22}))

    def test_delete_uses_key_when_before_is_sparse(self):
        raw = json.dumps({"op": "d", "before": {"quantity": 9}})
        key = json.dumps({"payload": {"warehouse_id": "ST-1", "product_id": 22, "lot_id": 3}})
        self.assertEqual(row_from_event(raw, key), ("d", {"warehouse_id": "ST-1", "product_id": 22,
                                                         "lot_id": 3, "quantity": 9}))

    def test_status_boundaries(self):
        self.assertEqual([stock_status(q) for q in (0, 1, 10, 11)], ["out", "low", "low", "normal"])
