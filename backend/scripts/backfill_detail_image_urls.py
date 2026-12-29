"""Assign MinIO image URLs to existing MongoDB product detail documents."""

import argparse
from pathlib import Path

from dotenv import load_dotenv
from pymongo import UpdateOne

from services.product.repositories.detail_image_urls import detail_image_urls
from services.product.repositories.mongo_product_repository import SNAPSHOT_KIND, snapshot_collection


def backfill(collection, apply=False):
    catalog = collection.find_one({"_id": "catalog", "kind": SNAPSHOT_KIND}, {"snapshot.products.id": 1})
    product_ids = {row["id"] for row in catalog["snapshot"]["products"]} if catalog else set()
    if not product_ids:
        raise ValueError("The MongoDB detail catalog is empty.")

    query = {"_id": {"$type": ["int", "long"]}, "kind": SNAPSHOT_KIND}
    projection = {"snapshot.product.id": 1, "snapshot.detail_image_urls": 1}

    def read_urls():
        return {row["_id"]: row["snapshot"].get("detail_image_urls")
                for row in collection.find(query, projection)
                if row.get("snapshot", {}).get("product", {}).get("id") == row["_id"]}

    existing = read_urls()
    if product_ids - existing.keys():
        raise ValueError(f"Missing detail documents: {len(product_ids - existing.keys())}")
    expected = {pid: detail_image_urls(pid) for pid in existing}
    changes = [UpdateOne({"_id": pid, "kind": SNAPSHOT_KIND, "snapshot.product.id": pid},
                         {"$set": {"snapshot.detail_image_urls": urls}})
               for pid, urls in expected.items() if existing[pid] != urls]
    if apply:
        for start in range(0, len(changes), 250):
            collection.bulk_write(changes[start:start + 250], ordered=False)
        if read_urls() != expected:
            raise RuntimeError("The persisted detail image URLs do not match the assignment.")
    return len(expected), len(changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    products, changes = backfill(snapshot_collection(), args.apply)
    print(f"Products: {products}, {'updated' if args.apply else 'pending'}: {changes}")
