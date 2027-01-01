# 여러 서비스가 함께 쓰는 상품 정보 조회입니다.
from sqlalchemy import bindparam, text

from .stock.ledger import online_stock

# 쇼핑몰 화면이 쓰는 상품 정보. 첫 화면 카탈로그와 검색 결과가 같은 모양을 쓴다.
# stock은 온라인 재고(물류센터 재고 합계)다.
# reviews_capped가 참이면 수집한 리뷰 수가 999에서 잘린 값이라(원본 표시 "999+") 정확한 수가 아니다.
# MariaDB에서 COALESCE(INT UNSIGNED, 0)는 DECIMAL이 되어 JSON에 문자열로 나가므로 정수 칼럼은 CAST한다.
PRODUCT_SELECT = """
    SELECT product_id AS id, category_id AS category, brand_name AS brand,
           product_name AS name, list_price AS list, sale_price AS price,
           CAST(COALESCE(review_count,0) AS UNSIGNED) AS source_review_count,
           CAST(COALESCE(review_count,0)+COALESCE(r.total,0) AS UNSIGNED) AS reviews,
           COALESCE(review_count_capped,0) AS reviews_capped,
           COALESCE(w.total,0) AS likes, image_url AS image, flags,
           CAST(COALESCE(st.quantity,0) AS UNSIGNED) AS stock,
           CAST(ROUND(rating_pct) AS UNSIGNED) AS rating
    FROM products
    LEFT JOIN {stock_source} st USING(product_id)
    LEFT JOIN (SELECT product_id,COUNT(*) total FROM reviews {products} GROUP BY product_id) r USING(product_id)
    LEFT JOIN (SELECT product_id,COUNT(*) total FROM wishlists {products} GROUP BY product_id) w USING(product_id)
"""


def product_select(connection, product_filter=None):
    """product_filter(예: "IN :ids")를 주면 그 상품만 읽고, 재고·리뷰·찜 집계도 그 상품으로 좁힌다."""
    products = f"WHERE product_id {product_filter}" if product_filter else ""
    return PRODUCT_SELECT.format(stock_source=online_stock(connection, product_filter), products=products) + products


def product_row(row, **extra):
    # MariaDB의 TINYINT(1)은 0·1로 읽히므로 JSON에는 참·거짓으로 보낸다.
    return {**row, "reviews_capped": bool(row["reviews_capped"]), **extra}


def read_products(connection, ids):
    """상품 ID 순서대로 상품 정보와 진열 분류(links: 분류 ID·진열 순위)를 돌려준다. 없는 ID는 빠진다."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    found = {row["id"]: product_row(row, links=[]) for row in connection.execute(
        text(product_select(connection, "IN :ids")).bindparams(bindparam("ids", expanding=True)),
        {"ids": ids},
    ).mappings()}
    links = text("""
        SELECT product_id AS id, category_id AS category, display_rank AS position
        FROM product_category_links WHERE product_id IN :ids ORDER BY display_rank, product_id
    """).bindparams(bindparam("ids", expanding=True))
    for row in connection.execute(links, {"ids": list(found)}).mappings():
        found[row["id"]]["links"].append({"category": row["category"], "position": row["position"]})
    return [found[i] for i in ids if i in found]
