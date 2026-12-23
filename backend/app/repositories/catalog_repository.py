from sqlalchemy import bindparam, text

from ..common.search import literal_contains_pattern
from .inventory_repository import ONLINE_STOCK

# 쇼핑몰 화면이 쓰는 상품 정보. 첫 화면 카탈로그와 검색 결과가 같은 모양을 쓴다.
# stock은 온라인 재고(물류센터 재고 합계)다.
# reviews_capped가 참이면 수집한 리뷰 수가 999에서 잘린 값이라(원본 표시 "999+") 정확한 수가 아니다.
# MariaDB에서 COALESCE(INT UNSIGNED, 0)는 DECIMAL이 되어 JSON에 문자열로 나가므로 정수 칼럼은 CAST한다.
PRODUCT_SELECT = f"""
    SELECT product_id AS id, category_id AS category, brand_name AS brand,
           product_name AS name, list_price AS list, sale_price AS price,
           CAST(COALESCE(review_count,0)+COALESCE(r.total,0) AS UNSIGNED) AS reviews,
           COALESCE(review_count_capped,0) AS reviews_capped,
           COALESCE(w.total,0) AS likes, image_url AS image, flags,
           CAST(COALESCE(st.quantity,0) AS UNSIGNED) AS stock,
           CAST(ROUND(rating_pct) AS UNSIGNED) AS rating
    FROM products
    LEFT JOIN {ONLINE_STOCK} st USING(product_id)
    LEFT JOIN (SELECT product_id,COUNT(*) total FROM reviews GROUP BY product_id) r USING(product_id)
    LEFT JOIN (SELECT product_id,COUNT(*) total FROM wishlists GROUP BY product_id) w USING(product_id)
"""


def _product(row, **extra):
    # MariaDB의 TINYINT(1)은 0·1로 읽히므로 JSON에는 참·거짓으로 보낸다.
    return {**row, "reviews_capped": bool(row["reviews_capped"]), **extra}


def read_products(connection, ids):
    """상품 ID 순서대로 상품 정보와 진열 분류(links: 분류 ID·진열 순위)를 돌려준다. 없는 ID는 빠진다."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return []
    found = {row["id"]: _product(row, links=[]) for row in connection.execute(
        text(PRODUCT_SELECT + " WHERE product_id IN :ids").bindparams(bindparam("ids", expanding=True)),
        {"ids": ids},
    ).mappings()}
    links = text("""
        SELECT product_id AS id, category_id AS category, display_rank AS position
        FROM product_category_links WHERE product_id IN :ids ORDER BY display_rank, product_id
    """).bindparams(bindparam("ids", expanding=True))
    for row in connection.execute(links, {"ids": list(found)}).mappings():
        found[row["id"]]["links"].append({"category": row["category"], "position": row["position"]})
    return [found[i] for i in ids if i in found]


def read_catalog(connection):
    def rows(sql):
        return [dict(row) for row in connection.execute(text(sql)).mappings()]

    return {
        "categories": rows("""
            SELECT category_id AS id, parent_id AS parent, category_name AS name
            FROM product_categories ORDER BY sort_order, category_id
        """),
        "products": [_product(row) for row in rows(PRODUCT_SELECT + " ORDER BY product_id")],
        "links": rows("""
            SELECT product_id AS id, category_id AS category, display_rank AS position
            FROM product_category_links ORDER BY display_rank, product_id
        """),
    }


# 전체 목록에는 긴 고시 내용을 포함하지 않고 상세 조회에서 공개 항목만 반환한다.
DISCLOSURE_FIELDS = (
    "volume_or_weight", "product_specification", "shelf_life", "directions",
    "manufacturer", "responsible_seller", "customized_seller", "country_of_origin",
    "ingredients", "functional_cosmetic_status", "precautions", "quality_guarantee",
    "customer_service_phone",
)


def read_stats(connection, pid, detail=None):
    # 등록 이벤트에는 고시의 예시 여부가 없으므로 origin은 원본에서 확인한다.
    fields = "" if detail else ", " + ", ".join("d." + field for field in DISCLOSURE_FIELDS)
    row = connection.execute(text(f"""
        SELECT CAST(COALESCE(p.review_count,0)+(SELECT COUNT(*) FROM reviews WHERE product_id=:pid) AS UNSIGNED) AS reviews,
               COALESCE(p.review_count_capped,0) AS reviews_capped,
               (SELECT COUNT(*) FROM wishlists WHERE product_id=:pid) AS likes,
               CAST(COALESCE((SELECT st.quantity FROM {ONLINE_STOCK} st WHERE st.product_id=:pid),0) AS UNSIGNED) AS stock,
               d.product_id AS disclosure_id, d.origin{fields}
        FROM products p
        LEFT JOIN product_disclosures d ON d.product_id=p.product_id
        WHERE p.product_id=:pid
    """), {"pid":pid}).mappings().first()
    if row is None:
        return None
    stats = _product(row)
    if detail:
        stats["product"] = detail["product"]
        disclosure = dict(detail["disclosure"])
    else:
        disclosure = {field: stats.pop(field) for field in DISCLOSURE_FIELDS}
    # 관리자가 직접 입력한 고시가 아니면 쇼핑몰에서 예시 안내를 붙인다.
    disclosure["is_example"] = stats.pop("origin") != "ADMIN"
    stats["disclosure"] = disclosure if stats.pop("disclosure_id") is not None else None
    return stats


def mask_author(email):
    """공개 화면의 작성자 표시. 이메일 아이디를 최대 두 글자까지만 보여 준다.
    1자 이하는 회원***, 2~3자는 첫 한 글자, 4자 이상은 첫 두 글자 (예: a***, ab***)."""
    local = (email or "").split("@")[0]
    if len(local) <= 1:
        return "회원***"
    return local[:1 if len(local) <= 3 else 2] + "***"


def read_reviews(connection, pid, limit, offset):
    """상품 상세에 보여 줄 회원 리뷰. 최신순이며 작성자는 가린다."""
    rows = connection.execute(text("""
        SELECT r.review_id AS id, r.created_at AS date, r.stars, r.body, u.email
        FROM reviews r JOIN users u ON u.user_id = r.user_id
        WHERE r.product_id = :pid
        ORDER BY r.created_at DESC, r.review_id DESC
        LIMIT :limit OFFSET :offset
    """), {"pid": pid, "limit": limit, "offset": offset}).mappings().all()
    summary = connection.execute(text("""
        SELECT COUNT(*) AS total, AVG(stars) AS average FROM reviews WHERE product_id = :pid
    """), {"pid": pid}).mappings().one()
    return {
        "total": summary["total"],
        # DECIMAL은 JSON에서 문자열이 되므로 소수 첫째 자리 실수로 보낸다.
        "average": round(float(summary["average"]), 1) if summary["average"] is not None else None,
        # id는 공개용 리뷰 번호(review_id)라 회원 ID·주문번호를 드러내지 않는다.
        "items": [{"id": r["id"], "date": r["date"], "stars": r["stars"], "body": r["body"],
                   "author": mask_author(r["email"])} for r in rows],
    }


def read_questions(connection, pid, limit, offset):
    """상품 상세에 보여 줄 공개 상품 Q&A. 작성자가 공개를 선택한 질문만, 최신순으로 작성자를 가려 돌려준다."""
    rows = connection.execute(text("""
        SELECT q.inquiry_id AS id, q.created_at AS date, q.category, q.title, q.body,
               q.answer, q.answered_at AS answered, u.email
        FROM inquiries q JOIN users u ON u.user_id = q.user_id
        WHERE q.product_id = :pid AND q.is_public
        ORDER BY q.inquiry_id DESC
        LIMIT :limit OFFSET :offset
    """), {"pid": pid, "limit": limit, "offset": offset}).mappings().all()
    total = connection.scalar(text(
        "SELECT COUNT(*) FROM inquiries WHERE product_id = :pid AND is_public"), {"pid": pid})
    return {
        "total": total,
        "items": [{**{k: r[k] for k in ("id", "date", "category", "title", "body", "answer", "answered")},
                   "author": mask_author(r["email"])} for r in rows],
    }


def read_stock(connection, ids):
    """상품 ID별 현재 온라인 재고(물류센터 재고 합계). 센터 재고가 없는 상품은 0(품절), 없는 상품은 빠진다."""
    ids = list(dict.fromkeys(ids))
    if not ids:
        return {}
    rows = connection.execute(text(f"""
        SELECT p.product_id, CAST(COALESCE(st.quantity,0) AS UNSIGNED)
        FROM products p LEFT JOIN {ONLINE_STOCK} st USING(product_id)
        WHERE p.product_id IN :ids
    """).bindparams(bindparam("ids", expanding=True)), {"ids": ids})
    return {product_id: stock for product_id, stock in rows}


def _keyword_condition(name):
    # 브랜드+상품명은 이어 붙여 비교하므로 "라운드랩독도"처럼 항목을 넘나드는 검색어도 찾는다.
    # 분류명과 혜택 표시(flags: 쿠폰·증정·오늘드림 등)는 include_categories가 참일 때만 본다.
    return f"""(
        LOWER(REPLACE(CONCAT_WS('', p.brand_name, p.product_name), ' ', '')) LIKE :{name} ESCAPE '!'
        OR (:include_categories AND LOWER(REPLACE(COALESCE(p.flags, ''), ' ', '')) LIKE :{name} ESCAPE '!')
        OR (:include_categories AND EXISTS (
            SELECT 1
            FROM product_categories c
            LEFT JOIN product_categories parent ON parent.category_id = c.parent_id
            WHERE (
                c.category_id = p.category_id OR EXISTS (
                    SELECT 1 FROM product_category_links l
                    WHERE l.product_id = p.product_id AND l.category_id = c.category_id
                )
            )
            AND LOWER(REPLACE(CONCAT_WS('', parent.category_name, c.category_name), ' ', '')) LIKE :{name} ESCAPE '!'
        ))
    )"""


def search_product_ids(connection, keywords, include_categories, pagination, sort, category_id, brand):
    """keywords의 모든 단어가 일치하는 상품을 상품 정보와 함께 돌려준다(AND). 단어마다 다른 항목에서 일치해도 된다."""
    patterns = {f"pattern{i}": literal_contains_pattern(keyword) for i, keyword in enumerate(keywords)}
    source = """
        FROM products p
        WHERE """ + " AND ".join(_keyword_condition(name) for name in patterns) + """
        AND (:brand IS NULL OR p.brand_name = :brand)
        AND (:category_id IS NULL OR EXISTS (
            SELECT 1 FROM product_categories c
            WHERE (c.category_id = :category_id OR c.parent_id = :category_id)
              AND (c.category_id = p.category_id OR EXISTS (
                  SELECT 1 FROM product_category_links l
                  WHERE l.product_id = p.product_id AND l.category_id = c.category_id
              ))
        ))
    """
    params = {**patterns, "include_categories": include_categories,
              "brand": brand, "category_id": category_id, "page_size": pagination.page_size,
              "offset": pagination.offset, "sort": sort}
    total = connection.scalar(text("SELECT COUNT(*) " + source), params)
    order = """
        ORDER BY
          CASE WHEN :sort = 'rank' THEN COALESCE((
              SELECT MIN(l.display_rank) FROM product_category_links l
              WHERE l.product_id = p.product_id
          ), 99999) END,
          CASE WHEN :sort = 'low' THEN p.sale_price END,
          CASE WHEN :sort = 'high' THEN p.sale_price END DESC,
          CASE WHEN :sort = 'sale' THEN COALESCE(GREATEST(0,
              ROUND(100 * (1 - p.sale_price / NULLIF(p.list_price, 0)))), 0) END DESC,
          CASE WHEN :sort = 'new' THEN p.product_id END DESC,
          p.product_id
        LIMIT :page_size OFFSET :offset
    """
    ids = list(connection.execute(text("SELECT p.product_id " + source + order), params).scalars())
    return pagination.result(read_products(connection, ids), total)
