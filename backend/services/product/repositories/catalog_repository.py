from sqlalchemy import bindparam, text

from common.product_queries import product_select, product_row
from common.stock.ledger import online_stock


def linked_product_ids(connection, category_ids):
    """상품 CDC에는 대표 분류만 있으므로 추가 진열 분류의 ID도 포함한다."""
    statement = text("""
        SELECT DISTINCT product_id FROM product_category_links
        WHERE category_id IN :ids
    """).bindparams(bindparam("ids", expanding=True))
    return list(connection.scalars(statement, {"ids": category_ids}))


def read_catalog(connection):
    def rows(sql):
        return [dict(row) for row in connection.execute(text(sql)).mappings()]

    return {
        "categories": rows("""
            SELECT category_id AS id, parent_id AS parent, category_name AS name
            FROM product_categories ORDER BY sort_order, category_id
        """),
        "products": [product_row(row) for row in rows(product_select(connection) + " ORDER BY product_id")],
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
PRODUCT_KEYS = ("category", "name", "brand", "list", "price", "image", "flags", "rating")


def read_stats(connection, pid, detail=None):
    # detail은 MongoDB에서 읽은 상품과 고시다. 읽지 못한 값은 원본으로 채운다.
    # 가격은 결제 금액과 어긋나지 않도록 항상 원본을 쓴다.
    row = connection.execute(text(f"""
        SELECT CAST(COALESCE(p.review_count,0)+(SELECT COUNT(*) FROM reviews WHERE product_id=:pid) AS UNSIGNED) AS reviews,
               COALESCE(p.review_count_capped,0) AS reviews_capped,
               (SELECT COUNT(*) FROM wishlists WHERE product_id=:pid) AS likes,
               CAST(COALESCE((SELECT st.quantity FROM {online_stock(connection, "= :pid")} st WHERE st.product_id=:pid),0) AS UNSIGNED) AS stock,
               p.category_id AS category, p.product_name AS name, p.brand_name AS brand,
               p.list_price AS list, p.sale_price AS price, p.image_url AS image, p.flags,
               CAST(ROUND(p.rating_pct) AS UNSIGNED) AS rating,
               d.product_id AS disclosure_id, d.origin, UNIX_TIMESTAMP(d.updated_at) AS disclosure_updated
        FROM products p
        LEFT JOIN product_disclosures d ON d.product_id=p.product_id
        WHERE p.product_id=:pid
    """), {"pid":pid}).mappings().first()
    if row is None:
        return None
    stats = product_row(row)
    stats["product"] = {"id": pid, **{key: stats.pop(key) for key in PRODUCT_KEYS}, **(detail["product"] if detail else {})}
    stats["disclosure"] = _disclosure(
        connection, pid, detail and detail["disclosure"],
        stats.pop("disclosure_id"), stats.pop("origin"), stats.pop("disclosure_updated"))
    return stats


def _disclosure(connection, pid, copy, exists, origin, updated):
    if exists is None:
        return None
    # 복제본이 원본과 같은 버전일 때만 쓴다. 내용과 예시 여부가 서로 다른 버전에서 섞이지 않게 한다.
    if copy and copy["origin"] == origin and copy["updated"] == int(updated):
        fields = copy["fields"]
    else:
        fields = connection.execute(text(f"""
            SELECT {", ".join(DISCLOSURE_FIELDS)} FROM product_disclosures WHERE product_id=:pid
        """), {"pid": pid}).mappings().one()
    # 관리자가 직접 입력한 고시가 아니면 쇼핑몰에서 예시 안내를 붙인다.
    return {**fields, "is_example": origin != "ADMIN"}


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
    """공개 문의를 최신순으로 표시하고 상품별 예시를 그 뒤에 붙인다."""
    rows = connection.execute(text("""
        SELECT id, date, category, title, body, answer, answered, email, is_example
        FROM (
            SELECT q.inquiry_id AS id, q.created_at AS date, q.category, q.title, q.body,
                   q.answer, q.answered_at AS answered, u.email, 0 AS is_example
            FROM inquiries q JOIN users u ON u.user_id = q.user_id
            WHERE q.product_id = :pid AND q.is_public
            UNION ALL
            SELECT pq.question_id, pq.created_at, pq.category, pq.title, pq.body,
                   pq.answer, pq.answered_at, NULL, 1
            FROM product_questions pq JOIN products p ON p.product_id = pq.product_id
            WHERE p.product_id = :pid AND pq.is_example = 1
        ) AS board
        ORDER BY is_example, id DESC
        LIMIT :limit OFFSET :offset
    """), {"pid": pid, "limit": limit, "offset": offset}).mappings().all()
    total = connection.scalar(text("""
        SELECT (SELECT COUNT(*) FROM inquiries WHERE product_id = :pid AND is_public)
             + (SELECT COUNT(*) FROM product_questions pq JOIN products p ON p.product_id = pq.product_id
                WHERE p.product_id = :pid AND pq.is_example = 1)
    """), {"pid": pid})
    return {
        "total": total,
        "items": [{
            **{k: r[k] for k in ("date", "category", "title", "body", "answer", "answered")},
            "id": -r["id"] if r["is_example"] else r["id"],
            "author": "예시" if r["is_example"] else mask_author(r["email"]),
        } for r in rows],
    }
