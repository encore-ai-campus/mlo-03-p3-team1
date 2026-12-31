import os

from common.search import split_keywords
from common.product_queries import read_products
from common.stock.queries import read_stock, read_stock_by_product, read_stores

from ..repositories.catalog_search_repository import search_product_ids
from ..repositories.elasticsearch_product_repository import search_products as es_products, SearchUnavailable


FAQ = (
    ("주문을 취소할 수 있나요?", "상품 준비를 시작하기 전까지 주문 상세에서 바로 취소할 수 있어요. 준비를 시작한 뒤에는 1:1 문의로 알려 주세요."),
    ("반품과 교환은 어디서 신청하나요?", "배송 완료된 주문에서 반품 또는 교환을 선택하세요. 신청 상태는 취소/반품/교환 내역에서 확인할 수 있어요."),
    ("배송비는 얼마인가요?", "상품 합계 3만원 이상은 무료이며, 3만원 미만은 3,000원입니다."),
    ("매장 재고와 배송지는 연결되나요?", "관심 매장은 상품 재고를 확인할 때 사용해요. 배송지는 주문서에서 별도로 선택하세요."),
    ("재입고 알림을 어떻게 신청하나요?", "관심 매장에서 품절인 상품의 상세 페이지에서 알림을 신청하세요. 재입고 알림 메뉴에서 매장별 상태를 확인할 수 있어요."),
)


def normalize(value):
    return value.strip().lower().replace(" ", "")


# 쇼핑몰 화면의 매장 권역 이름. warehouse.region_id 1(수도권)은 주소로 서울·인천·경기를 나눈다.
REGIONS = {2: "강원", 3: "전라", 4: "경상", 5: "충청", 6: "제주"}


def store_location(region_id, address):
    """DB 매장의 화면 권역과 경기 지역의 시 이름. 프론트 store_stock.js의 storeLocation과 같은 규칙이다."""
    if region_id != 1:
        return REGIONS.get(region_id, ""), ""
    province, city = ((address or "").split() + ["", ""])[:2]
    if province.startswith("서울"):
        return "서울", ""
    if province.startswith("인천"):
        return "인천", ""
    return "경기", city


def products(engine, query, include_categories, pagination, sort, category_id, brand, *, storefront=False):
    # 띄어쓰기로 나눈 단어를 각각 검색한다. 앞에서부터 최대 10개만 쓴다.
    keywords = split_keywords(query)
    if not keywords:
        return pagination.result([], 0)
    provider = os.getenv("PRODUCT_SEARCH_BACKEND", "mariadb").lower() if storefront else "mariadb"
    # 원본 자료의 리뷰수는 검색 인덱스에 저장하지 않으므로 페이지 전체를 DB에서 정렬한다.
    if sort == "source_reviews" and provider == "elasticsearch":
        provider = "mariadb"
    if provider == "elasticsearch":
        items, total = es_products(query, include_categories, pagination, sort, category_id, brand)
        if items:
            needs_stats = [item["id"] for item in items if item.get("reviews", 0) is None]
            has_stats = [item["id"] for item in items if item.get("reviews", 0) is not None]
            with engine.begin() as connection:
                current = {item["id"]: item for item in read_products(connection, needs_stats)}
                stocks = read_stock(connection, has_stats) if has_stats else {}
            for item in items:
                if item.get("reviews", 0) is None:
                    card = current.get(item["id"], {})
                    item.update(reviews=card.get("reviews", 0), likes=card.get("likes", 0),
                                rating=card.get("rating"), stock=card.get("stock", 0))
                else:
                    item["stock"] = stocks.get(item["id"], 0)
        return pagination.result(items, total)
    if provider != "mariadb":
        raise SearchUnavailable("Invalid product search backend setting.")
    with engine.begin() as connection:
        return search_product_ids(connection, keywords, include_categories, pagination, sort, category_id, brand)


def store_ids(engine, query, region="", city="", stock_product_id=None):
    """DB 오프라인 매장 중 검색어(매장 코드·이름·주소·권역·시)와 권역·시 조건에 맞는 매장 ID.
    stock_product_id가 있으면 그 상품의 매장 재고가 많은 순, 같으면 매장 ID 순이다."""
    keyword = normalize(query)
    with engine.begin() as connection:
        rows = read_stores(connection)
        stock = read_stock_by_product(connection, stock_product_id) if stock_product_id is not None else {}
    ids = []
    for row in rows:
        store_region, store_city = store_location(row["region_id"], row["address"])
        if (not region or region == store_region) and (not city or city == store_city) and any(
            keyword in normalize(value or "")
            for value in (row["code"], row["name"], row["address"], store_region, store_city)
        ):
            ids.append(row["code"])
    if stock_product_id is not None:
        ids.sort(key=lambda code: (-stock.get(code, 0), code))
    return ids


def faq(query):
    keyword = normalize(query)
    return [(question, answer) for question, answer in FAQ if keyword in normalize(question + answer)]
