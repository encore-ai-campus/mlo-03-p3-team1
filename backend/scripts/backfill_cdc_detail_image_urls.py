"""Assign the existing MinIO image sets to MongoDB CDC products."""

import argparse
from pathlib import Path

from dotenv import load_dotenv
from pymongo import UpdateOne

from services.product.repositories.detail_image_urls import detail_image_urls
from services.product.repositories.mongo_product_repository import PRODUCT_CDC_COLLECTION, cdc_database


def backfill(collection, apply=False):
    query = {"_id.product_id": {"$type": ["int", "long"]}}
    projection = {"detail_image_urls": 1}
    rows = list(collection.find(query, projection))
    changes = [
        UpdateOne({"_id": row["_id"]}, {"$set": {"detail_image_urls": urls}})
        for row in rows
        if row.get("detail_image_urls") != (urls := detail_image_urls(row["_id"]["product_id"]))
    ]
    if apply:
        for start in range(0, len(changes), 250):
            collection.bulk_write(changes[start:start + 250], ordered=False)
        pending = sum(
            row.get("detail_image_urls") != detail_image_urls(row["_id"]["product_id"])
            for row in collection.find(query, projection)
        )
        if pending:
            raise RuntimeError(f"{pending} CDC products still need image URLs. Run the backfill again.")
    return len(rows), len(changes)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    products, changes = backfill(cdc_database()[PRODUCT_CDC_COLLECTION], args.apply)
    print(f"Products: {products}, {'updated' if args.apply else 'pending'}: {changes}")
