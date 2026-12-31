"""Index saved MariaDB search documents into a fresh ES test index."""

import argparse
import json
from itertools import chain
from pathlib import Path
from uuid import uuid4

from dotenv import load_dotenv
from sqlalchemy.exc import SQLAlchemyError

from common.database.connection import get_engine
from services.search.repositories.product_search_document_repository import read_saved_document, read_saved_documents
from scripts.product_search_es import es_request, index_mapping

BATCH_SIZE = 500


def saved_batches(connection, product_id):
    if product_id is not None:
        yield [read_saved_document(connection, product_id)]
        return
    after_id = 0
    while documents := read_saved_documents(connection, after_id, BATCH_SIZE):
        yield documents
        after_id = documents[-1]["product_id"]


def bulk_body(documents):
    return "".join(
        json.dumps(row, ensure_ascii=False) + "\n"
        for document in documents
        for row in ({"index": {"_id": str(document["product_id"])}}, document)
    ).encode("utf-8")


def index_documents(send, batches):
    iterator = iter(batches)
    first_batch = next(iterator, None)
    if not first_batch:
        raise ValueError("product_search_documents에 적재할 상품이 없습니다.")
    def validate(documents):
        if any(type(document.get("source_review_count")) is not int or document["source_review_count"] < 0
               for document in documents):
            raise ValueError("검색 문서에 source_review_count가 없습니다. 검색 문서 테이블을 다시 생성하세요.")
    validate(first_batch)
    index = f"omni-products-projection-{uuid4().hex[:12]}"
    if not send("PUT", f"/{index}", index_mapping()).get("acknowledged"):
        raise ValueError(f"ES가 인덱스 생성을 확인하지 않았습니다: {index}")
    print(f"테스트 인덱스: {index}", flush=True)
    total = 0
    for documents in chain([first_batch], iterator):
        validate(documents)
        result = send("POST", f"/{index}/_bulk", bulk_body(documents))
        items = result["items"]
        if result["errors"] or len(items) != len(documents):
            failed = [item["index"].get("_id", "?") for item in items if item["index"]["status"] >= 300]
            raise ValueError(f"ES Bulk 적재 실패: {index}, 실패 상품 ID: {failed[:10]}")
        total += len(documents)
    send("POST", f"/{index}/_refresh")
    count = send("GET", f"/{index}/_count")["count"]
    if count != total:
        raise ValueError(f"ES 문서 수 불일치: {index}, 적재={total}, 조회={count}")
    return index, total


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--product-id", type=int)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Create and fill a new ES test index")
    args = parser.parse_args()
    if args.product_id is not None and args.product_id < 1:
        parser.error("Use a positive product ID")
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    try:
        with get_engine().begin() as connection:
            connection.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
            batches = saved_batches(connection, args.product_id)
            if args.apply:
                index, total = index_documents(es_request(), batches)
                print(f"적재 완료: {index}, 상품 {total}건")
            else:
                print(f"미리 보기 완료: 상품 {sum(map(len, batches))}건")
    except (OSError, ValueError) as error:
        parser.exit(1, f"{error}\n")
    except SQLAlchemyError as error:
        parser.exit(1, f"저장된 검색 문서 조회 실패: {type(error).__name__}. 테이블과 권한을 확인하세요.\n")


if __name__ == "__main__":
    main()
