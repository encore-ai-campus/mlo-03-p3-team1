from sqlalchemy import text

from common.product_queries import PRODUCT_SELECT, product_row
from common.stock.ledger import ONLINE_STOCK


def read_catalog(connection):
    def rows(sql):
        return [dict(row) for row in connection.execute(text(sql)).mappings()]

    return {
        "categories": rows("""
            SELECT category_id AS id, parent_id AS parent, category_name AS name
            FROM product_categories ORDER BY sort_order, category_id
        """),
        "products": [product_row(row) for row in rows(PRODUCT_SELECT + " ORDER BY product_id")],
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
    # detail은 MongoDB에서 읽은 상품과 고시다. 고시가 없으면 원본에서 읽고, 예시 여부(origin)는 항상 원본에서 확인한다.
    disclosure = detail["disclosure"] if detail else None
    fields = "" if disclosure else ", " + ", ".join("d." + field for field in DISCLOSURE_FIELDS)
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
    stats = product_row(row)
    if detail:
        stats["product"] = detail["product"]
    if disclosure is None:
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
