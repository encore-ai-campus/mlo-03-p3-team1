"""Build one product search document and optionally verify it in a fresh ES test index."""

import argparse
import json
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv

from common.search import split_keywords
from common.database.connection import get_engine
from services.search.repositories.product_search_document_repository import read_document, read_saved_document
from scripts.product_search_es import es_request, index_mapping, search_query

ROOT = Path(__file__).resolve().parents[1]


def verify(send, document, queries, name_only_miss):
    version = send("GET", "/")["version"]["number"]
    index = f"omni-products-smoke-{uuid4().hex[:12]}"
    response = send("PUT", f"/{index}", index_mapping())
    if not response.get("acknowledged"):
        raise ValueError(f"Elasticsearch did not acknowledge index creation: {index}")
    print(f"Elasticsearch {version}, test index: {index}")
    product_id = document["product_id"]
    send("PUT", f"/{index}/_doc/{product_id}?refresh=wait_for", document)
    scenarios = [(query, True, [product_id]) for query in queries]
    scenarios.extend((query, False, []) for query in name_only_miss)
    for query, include_categories, expected in scenarios:
        result = send("POST", f"/{index}/_search", search_query(query, include_categories))
        ids = [hit["_source"]["product_id"] for hit in result["hits"]["hits"]]
        if result.get("timed_out") or result["_shards"]["failed"] or ids != expected:
            raise ValueError(f"Search check failed: {query!r}, expected {expected}, got {ids}")
        print(f"{query!r}, include_categories={include_categories}: {ids}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--product-id", type=int, required=True)
    parser.add_argument("--query", action="append", required=True, help="Query that must match the sample")
    parser.add_argument("--name-only-miss", action="append", default=[], help="Query excluded in name-only mode")
    parser.add_argument("--from-table", action="store_true", help="Read the saved search projection")
    parser.add_argument("--apply", action="store_true", help="Create a new one-document ES test index")
    args = parser.parse_args()
    if args.product_id < 1 or any(not split_keywords(q) for q in args.query + args.name_only_miss):
        parser.error("Use a positive product ID and non-blank queries")
    load_dotenv(ROOT / ".env")
    try:
        with get_engine().begin() as connection:
            connection.exec_driver_sql("START TRANSACTION READ ONLY")
            read = read_saved_document if args.from_table else read_document
            document = read(connection, args.product_id)
        if args.apply:
            verify(es_request(), document, args.query, args.name_only_miss)
        else:
            print(json.dumps(document, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as error:
        parser.exit(status=1, message=f"{error}\n")


if __name__ == "__main__":
    main()
