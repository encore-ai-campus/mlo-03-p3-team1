import json
from functools import cache
from pathlib import Path

from ...repositories.catalog_repository import search_product_ids


FAQ = (
    ("주문을 취소할 수 있나요?", "주문/배송 조회에서 상품 준비 중까지 주문을 취소할 수 있어요."),
    ("반품과 교환은 어디서 신청하나요?", "배송 완료된 주문에서 반품 또는 교환을 선택하세요. 신청 상태는 취소/반품/교환 내역에서 확인할 수 있어요."),
    ("배송비는 얼마인가요?", "상품 합계 3만원 이상은 무료이며, 3만원 미만은 3,000원입니다."),
    ("매장 재고와 배송지는 연결되나요?", "관심 매장은 상품 재고를 확인할 때 사용해요. 배송지는 주문서에서 별도로 선택하세요."),
    ("재입고 알림을 어떻게 신청하나요?", "관심 매장에서 품절인 상품의 상세 페이지에서 알림을 신청하세요. 재입고 알림 메뉴에서 매장별 상태를 확인할 수 있어요."),
)


def normalize(value):
    return value.strip().lower().replace(" ", "")


@cache
def stores():
    return json.loads(Path(__file__).with_name("store_search.json").read_text(encoding="utf-8"))


PRODUCT_KEYWORD_LIMIT = 10


def products(engine, query, include_categories, pagination, sort, category_id, brand):
    # 띄어쓰기로 나눈 단어를 각각 검색한다. 앞에서부터 최대 10개만 쓴다.
    keywords = [word.lower() for word in query.split()][:PRODUCT_KEYWORD_LIMIT]
    if not keywords:
        return pagination.result([], 0)
    with engine.begin() as connection:
        return search_product_ids(connection, keywords, include_categories, pagination, sort, category_id, brand)


def simulated_quantity(product_id, store_id):
    seed = ((product_id * 2654435761) ^ (store_id * 1597334677)) & 0xFFFFFFFF
    return (seed ^ (seed >> 16)) % 31


def store_ids(query, region="", city="", stock_product_id=None):
    keyword = normalize(query)
    ids = [
        int(code[3:])
        for code, name, store_region, store_city in stores()
        if (not region or region == store_region)
        and (not city or city == store_city)
        and any(keyword in normalize(value) for value in (code, name, store_region, store_city))
    ]
    if stock_product_id is not None:
        ids.sort(key=lambda store_id: (-simulated_quantity(stock_product_id, store_id), store_id))
    return ids


def faq(query):
    keyword = normalize(query)
    return [(question, answer) for question, answer in FAQ if keyword in normalize(question + answer)]
