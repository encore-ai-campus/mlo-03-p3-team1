import json
import unittest
from pathlib import Path

KAFKA_CONFIGS = Path(__file__).resolve().parents[3] / "infra/kafka_connect/admin_lot_cdc"
LOT_TOPICS = {
    "cdc_logistics_inventory_lot",
    "cdc_logistics_warehouse_lot_stock",
    "cdc_logistics_stock_lot_movement",
}


class LotPipelineTest(unittest.TestCase):
    def test_all_lot_topics_have_one_mongo_sink_and_bronze_archive(self):
        for topic in LOT_TOPICS:
            with self.subTest(topic=topic):
                name = f"{topic}_mongodb_sink"
                sink = json.loads((KAFKA_CONFIGS / f"{name}.example.json").read_text(encoding="utf-8"))
                config = sink["config"]
                self.assertEqual(sink["name"], name)
                self.assertEqual(config["connector.class"], "com.mongodb.kafka.connect.MongoSinkConnector")
                self.assertEqual(config["topics"], topic)
                self.assertEqual(config["collection"], topic)
                self.assertEqual(config["change.data.capture.handler"],
                                 "com.mongodb.kafka.connect.sink.cdc.debezium.rdbms.RdbmsHandler")
                self.assertEqual(config["key.converter.schemas.enable"], "true")
                self.assertEqual(config["value.converter.schemas.enable"], "true")

        routes = json.loads((KAFKA_CONFIGS / "source_routes.json").read_text(encoding="utf-8"))
        bronze = json.loads((KAFKA_CONFIGS / "lot_bronze_s3_sink.example.json").read_text(encoding="utf-8"))
        self.assertCountEqual([topic for key, topic in routes.items() if key.endswith(".replacement")], LOT_TOPICS)
        self.assertCountEqual(bronze["config"]["topics"].split(","), LOT_TOPICS)
