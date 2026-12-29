"""상품 상세 조회용 공개 데이터 생성. MariaDB는 읽기 전용으로 사용한다."""
import argparse
from collections import defaultdict
from pathlib import Path

from dotenv import load_dotenv
from fastapi.encoders import jsonable_encoder
from pymongo import UpdateOne
from sqlalchemy import text

from common.database.connection import get_engine
from services.product.repositories.catalog_repository import DISCLOSURE_FIELDS, read_catalog, read_questions, read_reviews
from services.product.repositories.detail_image_urls import detail_image_urls
from services.product.repositories.mongo_product_repository import SNAPSHOT_KIND, snapshot_collection
from common.stock.queries import STORE_TYPE, read_stores


def examples(product, sub, disclosure):
    # 올리브영 상품 페이지의 용량·구성·혜택 표시를 참고한 테스트 문구. 회원 집계에는 포함하지 않는다.
    volume = (disclosure or {}).get("volume_or_weight")
    name = product["name"]
    if "리필" in name:
        review = "본품과 리필을 따로 찾지 않아도 돼서 구성이 마음에 들었어요."
        question = "리필까지 포함된 구성인가요?"
        answer = f"상품명에 표시된 리필 구성을 확인해 주세요. 등록된 용량은 {volume or '상세 정보 참조'}입니다."
    elif "기획" in name or "세트" in name:
        review = f"{sub} 상품을 하나씩 고를 때보다 세트로 비교하니 선택하기 편했어요."
        question = "세트 구성과 용량을 어디서 확인하나요?"
        answer = "상품명에서 구성을, 상품 상세 정보의 용량 또는 중량 항목에서 규격을 확인할 수 있어요."
    elif "쿠폰" in (product.get("flags") or ""):
        review = "쿠폰 표시와 판매가가 같이 보여서 다른 상품과 비교하기 편했어요."
        question = "표시된 가격은 한 개 기준인가요?"
        answer = "상품 단가는 1개 기준이며 수량을 바꾸면 상품 합계가 달라져요."
    else:
        review = f"{product['brand']}의 {sub} 상품을 찾다가 상세 설명을 보고 골랐어요."
        question = "가까운 매장에도 재고가 있는지 알 수 있나요?"
        answer = "상품 상세에서 가까운 재고 매장 보기를 선택하면 매장별 수량을 확인할 수 있어요."
    return {"review": {"body": review, "stars": 4 + product["id"] % 2},
            "question": {"title": question, "answer": answer}}


def snapshot(connection, include_examples=False):
    catalog = read_catalog(connection)
    categories = {row["id"]: row for row in catalog["categories"]}
    disclosures = {}
    for row in connection.execute(text(
        f"SELECT product_id, origin, {', '.join(DISCLOSURE_FIELDS)} FROM product_disclosures"
    )).mappings():
        disclosures[row["product_id"]] = {
            **{key: row[key] for key in DISCLOSURE_FIELDS}, "is_example": row["origin"] != "ADMIN",
        }
    stores = read_stores(connection)
    quantities = defaultdict(dict)
    for pid, code, quantity in connection.execute(text("""
        SELECT ws.product_id, ws.warehouse_id, ws.quantity FROM warehouse_stock ws
        JOIN warehouse w USING(warehouse_id) WHERE w.facility_type=:kind AND ws.quantity>0
    """), {"kind": STORE_TYPE}):
        quantities[pid][code] = quantity
    # 기존 공개 API의 작성자 마스킹·정렬을 그대로 사용하고 빈 상품은 조회하지 않는다.
    reviews = {pid: read_reviews(connection, pid, count, 0) for pid, count in
               connection.execute(text("SELECT product_id,COUNT(*) FROM reviews GROUP BY product_id")).all()}
    questions = {pid: read_questions(connection, pid, count, 0) for pid, count in connection.execute(text(
        """SELECT product_id, COUNT(*) FROM (
            SELECT product_id FROM inquiries WHERE is_public=1 AND product_id IS NOT NULL
            UNION ALL
            SELECT product_id FROM product_questions WHERE is_example=1
        ) AS questions GROUP BY product_id"""
    )).all()}
    details = {}
    for product in catalog["products"]:
        pid = product["id"]
        category = categories[product["category"]]
        detail = {
            "product": product,
            "detail_image_urls": detail_image_urls(pid),
            "category": {"name": category["name"], "parent": categories[category["parent"]]["name"]},
            "disclosure": disclosures.get(pid),
            "store_stock": quantities[pid],
            "review_board": reviews.get(pid, {"total": 0, "average": None, "items": []}),
            "question_board": questions.get(pid, {"total": 0, "items": []}),
        }
        if include_examples:
            detail["examples"] = examples(product, category["name"], detail["disclosure"])
        details[pid] = jsonable_encoder(detail)
    return details, jsonable_encoder({**catalog, "stores": stores})


def load_snapshot(include_examples=False):
    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    with get_engine().connect() as connection:
        connection.exec_driver_sql("START TRANSACTION WITH CONSISTENT SNAPSHOT, READ ONLY")
        return snapshot(connection, include_examples)


def publish(collection, details, catalog):
    # 원본 메시지와 다른 키를 사용하고 이 스크립트가 관리하는 문서만 갱신한다.
    if not details or {p["id"] for p in catalog["products"]} != set(details):
        raise ValueError("카탈로그와 상품 상세 ID를 확인해 주세요.")
    for key, data in details.items():
        if data["product"]["id"] != key:
            raise ValueError("상품 ID가 일치하지 않습니다.")
    kind = SNAPSHOT_KIND
    if collection.name not in collection.database.list_collection_names():
        raise ValueError("기존 조회 대상 컬렉션을 지정해 주세요.")
    if collection.find_one({"_id": {"$in": [*details, "catalog"]}, "kind": {"$ne": kind}}, {"_id": 1}):
        raise ValueError("기존 문서와 키가 충돌합니다.")
    entries = list(details.items())
    for start in range(0, len(entries), 250):
        batch = entries[start:start+250]
        collection.bulk_write([
            UpdateOne({"_id": pid, "kind": kind}, {"$set": {"snapshot": data}}, upsert=True)
            for pid, data in batch
        ])
    collection.update_one({"_id": "catalog", "kind": kind}, {"$set": {"snapshot": catalog}}, upsert=True)
    expected = {**details, "catalog": catalog}
    for row in collection.find({"kind": kind}, {"snapshot": 1}):
        if row["_id"] in expected and expected.pop(row["_id"]) != row["snapshot"]:
            raise RuntimeError(f"저장 결과 불일치: {row['_id']}")
    if expected:
        raise RuntimeError(f"저장 누락: {len(expected)}건")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--examples", action="store_true")
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    details, catalog = load_snapshot(args.examples)
    print("products", len(details), "stores", len(catalog["stores"]))
    if args.apply:
        publish(snapshot_collection(), details, catalog)
        print("verified", len(details), "products and catalog")
