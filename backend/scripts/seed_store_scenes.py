"""Preview or assign initial 3D sizes and visitor counts for existing stores."""

import argparse
import json
import re
from collections import Counter, defaultdict
from math import cos, radians
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text

from common.database.connection import get_engine
from common.stock.queries import STORE_TYPE


MAJOR_VENUE = re.compile(r"타운|플래그십|백화점|스타필드|코엑스|타임스퀘어|롯데몰|더현대|아이파크몰")
BUSY_VENUE = re.compile(r"역(?:점|사|앞|광장|북부|남부|서부|동부|중앙|$)|터미널|공항|대학로|아울렛|이마트|홈플러스")
VISITORS = {"small": 3, "medium": 6, "large": 10}


def ranked_stores(stores):
    scores = []
    for store in stores:
        latitude = float(store["latitude"])
        longitude = float(store["longitude"])
        km_per_lon = 111.32 * cos(radians(latitude))
        nearby = sum(
            (111.32 * (float(other["latitude"]) - latitude)) ** 2
            + (km_per_lon * (float(other["longitude"]) - longitude)) ** 2 <= 1
            for other in stores
        ) - 1
        name = store["name"]
        venue = 12 if MAJOR_VENUE.search(name) else 5 if BUSY_VENUE.search(name) else 0
        scores.append((nearby + venue, store["warehouse_id"], store))
    return sorted(scores, key=lambda row: (-row[0], row[1]))


def assignments(stores):
    count = len(stores)
    large = (count * 15 + 50) // 100
    medium = (count * 30 + 50) // 100
    for index, (score, warehouse_id, store) in enumerate(ranked_stores(stores)):
        size = "large" if index < large else "medium" if index < large + medium else "small"
        yield {
            "warehouse_id": warehouse_id, "size": size, "visitor_count": VISITORS[size],
            "name": store["name"], "region_id": store["region_id"], "score": score,
        }


def seed(engine, apply):
    with engine.begin() as conn:
        stores = conn.execute(text("""
            SELECT warehouse_id, name, region_id, latitude, longitude
            FROM warehouse WHERE facility_type=:store_type
        """), {"store_type": STORE_TYPE}).mappings().all()
        if not stores:
            raise ValueError("오프라인 매장이 없습니다.")
        plan = list(assignments(stores))
        by_region = defaultdict(Counter)
        for row in plan:
            by_region[row["region_id"]][row["size"]] += 1
        result = {
            "planned": dict(Counter(row["size"] for row in plan)),
            "regions": dict(by_region),
            "examples": {size: next((row for row in plan if row["size"] == size), None) for size in VISITORS},
        }
        if apply:
            conn.execute(text("""
                INSERT INTO store_scenes (warehouse_id, size, visitor_count)
                VALUES (:warehouse_id, :size, :visitor_count)
                ON DUPLICATE KEY UPDATE warehouse_id=VALUES(warehouse_id)
            """), plan)
            saved = dict(conn.execute(text("""
                SELECT s.size, COUNT(*) FROM warehouse w
                JOIN store_scenes s USING (warehouse_id)
                WHERE w.facility_type=:store_type GROUP BY s.size
            """), {"store_type": STORE_TYPE}).all())
            if sum(saved.values()) != len(stores):
                raise ValueError("오프라인 매장 설정 저장 건수가 일치하지 않습니다.")
            result["saved"] = saved
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true", help="Save settings for stores without an existing row.")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    print(json.dumps(seed(get_engine(), args.apply), ensure_ascii=False))


if __name__ == "__main__":
    main()
