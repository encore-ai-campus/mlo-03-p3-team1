"""홈·목록 카드 전용 조회. 상세 이미지와 리뷰 본문은 읽지 않는다."""
from pymongo.errors import PyMongoError
from sqlalchemy import bindparam, text

from . import mongo_product_repository as mongo


CARD_FIELDS = {
    "_id": 0, "id": "$_id.product_id", "category": "$category_id",
    "brand": "$brand_name", "name": "$product_name", "list": "$list_price",
    "price": "$sale_price", "image": "$image_url",
    "source_review_count": {"$ifNull": ["$review_count", 0]},
}
SORT_FIELDS = {
    "source_reviews": {"source_review_count": -1},
    "low": {"price": 1},
    "high": {"price": -1},
    "sale": {"discount": -1},
}
TOOL_NAMES = {
    "퍼프": "퍼프", "브러시": "브러시|브러쉬", "스펀지": "스펀지|스폰지",
    "툴 클렌징": "클리너|클렌|세척|워시|클린|세정",
}


def read_card_page(page, page_size, sort, *, category_ids, linked_ids, theme, tool, brands):
    filters = []
    if category_ids:
        filters.extend([{"category_id": {"$in": category_ids}}, {"_id.product_id": {"$in": linked_ids}}])
    if theme:
        filters.extend([{"product_name": {"$regex": theme}}, {"brand_name": {"$regex": theme}}])
    match = {"$or": filters} if filters else {}
    if tool:
        match["product_name"] = {"$regex": TOOL_NAMES[tool]}

    # 브랜드 목록은 브랜드 필터를 적용하기 전에 구한다. 할인율은 화면의 Math.round와 맞춘다.
    cards = [{"$match": {"brand": {"$in": brands}}}] if brands else []
    items = []
    if sort == "sale":
        items.append({"$set": {"discount": {"$cond": [
            {"$gt": ["$list", 0]},
            {"$floor": {"$add": [0.5, {"$multiply": [100, {"$subtract": [1, {"$divide": ["$price", "$list"]}]}]}]}},
            0,
        ]}}})
    items.extend([
        {"$sort": {**SORT_FIELDS[sort], "id": 1}},
        {"$skip": (page - 1) * page_size},
        {"$limit": page_size},
        {"$project": {"discount": 0}},
    ])
    facets = {"items": [*cards, *items], "count": [*cards, {"$count": "total"}]}
    if category_ids and not theme:
        facets["brands"] = [{"$group": {"_id": "$brand"}}]
    try:
        collection = mongo.cdc_database()[mongo.PRODUCT_CDC_COLLECTION]
        result = next(collection.aggregate([
            {"$match": match}, {"$project": CARD_FIELDS}, {"$facet": facets},
        ], maxTimeMS=4000))
        return {
            "items": result["items"], "total": result["count"][0]["total"] if result["count"] else 0,
            "brands": [row["_id"] for row in result.get("brands", [])],
            "page": page, "page_size": page_size,
        }
    except (PyMongoError, ValueError, KeyError, StopIteration) as exc:
        raise mongo.SnapshotUnavailable("상품 목록을 불러오지 못했어요.") from exc


def read_local_card_page(connection, page, page_size, sort, *, category_ids, theme, tool, brands):
    """MongoDB를 구성하지 않은 개발 환경에서도 한 페이지의 카드만 전송한다."""
    order = {
        "source_reviews": "COALESCE(review_count, 0) DESC",
        "low": "sale_price ASC", "high": "sale_price DESC",
        "sale": "COALESCE(ROUND(100 * (1 - 1.0 * sale_price / NULLIF(list_price, 0))), 0) DESC",
    }[sort]
    params = {}
    conditions = []
    if category_ids:
        conditions.extend([
            "category_id IN :categories",
            "product_id IN (SELECT product_id FROM product_category_links WHERE category_id IN :categories)",
        ])
        params["categories"] = category_ids
    if theme:
        conditions.extend(["product_name LIKE :theme", "brand_name LIKE :theme"])
        params["theme"] = f"%{theme}%"
    source = " FROM products WHERE " + ("(" + " OR ".join(conditions) + ")" if conditions else "1=1")
    if tool:
        patterns = []
        for i, name in enumerate(TOOL_NAMES[tool].split("|")):
            patterns.append(f"product_name LIKE :tool{i}")
            params[f"tool{i}"] = f"%{name}%"
        source += " AND (" + " OR ".join(patterns) + ")"

    def query(sql):
        lists = [bindparam(key, expanding=True) for key, value in params.items() if isinstance(value, list)]
        return connection.execute(text(sql).bindparams(*lists), params)

    choices = list(query("SELECT DISTINCT brand_name" + source).scalars()) if category_ids and not theme else []
    if brands:
        source += " AND brand_name IN :brands"
        params["brands"] = brands
    total = query("SELECT COUNT(*)" + source).scalar_one()
    params.update(size=page_size, offset=(page - 1) * page_size)
    rows = query("""
        SELECT product_id AS id, category_id AS category, product_name AS name, brand_name AS brand,
               list_price AS list, sale_price AS price, image_url AS image, review_count AS source_review_count
    """ + source + f" ORDER BY {order}, product_id LIMIT :size OFFSET :offset")
    return {"items": [dict(row) for row in rows.mappings()], "total": total,
            "brands": choices, "page": page, "page_size": page_size}
