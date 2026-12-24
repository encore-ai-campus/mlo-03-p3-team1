"""Build search projections from the MariaDB catalog."""

import argparse
import json
from pathlib import Path

from dotenv import load_dotenv
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from common.database.connection import get_engine
from services.search.repositories.product_search_document_repository import read_document, read_documents, save_documents

BATCH_SIZE = 500
PRODUCT_IDS = text("""
    SELECT product_id FROM products WHERE product_id > :after_id
    ORDER BY product_id LIMIT :batch_size
""")


def build_all(connection, apply):
    after_id = 0
    total = 0
    while True:
        product_ids = connection.execute(PRODUCT_IDS, {
            "after_id": after_id, "batch_size": BATCH_SIZE,
        }).scalars().all()
        if not product_ids:
            return total
        documents = read_documents(connection, product_ids)
        if apply:
            save_documents(connection, documents)
        total += len(documents)
        after_id = product_ids[-1]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--product-id", type=int)
    selection.add_argument("--all", action="store_true")
    parser.add_argument("--apply", action="store_true", help="Write to product_search_documents")
    args = parser.parse_args()
    if args.product_id is not None and args.product_id < 1:
        parser.error("Use a positive product ID")
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    access = "READ WRITE" if args.apply else "READ ONLY"
    try:
        with get_engine().begin() as connection:
            connection.exec_driver_sql(f"START TRANSACTION WITH CONSISTENT SNAPSHOT, {access}")
            if args.all:
                total = build_all(connection, args.apply)
            else:
                document = read_document(connection, args.product_id)
                if args.apply:
                    save_documents(connection, [document])
                else:
                    print(json.dumps(document, ensure_ascii=False, indent=2))
                total = 1
        print(f"{'저장' if args.apply else '미리 보기'} 완료: 상품 {total}건")
    except ValueError as error:
        parser.exit(1, f"{error}\n")
    except SQLAlchemyError as error:
        parser.exit(1, f"검색 문서 생성 실패: {type(error).__name__}. DB 연결, 테이블과 권한을 확인하세요.\n")


if __name__ == "__main__":
    main()
