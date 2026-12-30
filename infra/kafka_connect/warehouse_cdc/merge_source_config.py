"""Merge the inventory routes into a saved product-connector config."""

import json
import sys
from pathlib import Path

TABLES = ("umni.warehouse_stock", "umni.stock_movements")
ROUTES = ("routeWarehouseStock", "routeStockMovement")


def merge(config, routes):
    if config.get("topic.prefix") != "shop":
        raise ValueError("Expected the existing shop topic prefix")
    for key, entries in (("table.include.list", TABLES), ("transforms", ROUTES)):
        if not config.get(key):
            raise ValueError(f"Expected existing {key}")
        current = [item.strip() for item in config[key].split(",")]
        config[key] = ",".join(dict.fromkeys([*current, *entries]))
    for key, value in routes.items():
        if key in config and config[key] != value:
            raise ValueError(f"Existing connector setting conflicts with {key}")
        config[key] = value
    return config


if __name__ == "__main__":
    route_file = Path(__file__).with_name("source_routes.json")
    json.dump(merge(json.load(sys.stdin), json.loads(route_file.read_text())), sys.stdout)
