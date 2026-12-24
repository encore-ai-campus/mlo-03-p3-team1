# 1:1 문의·상품 Q&A(inquiries) 관련 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 답변은 answer 칼럼 하나에 저장하며, 값이 있으면 답변 완료입니다.
from sqlalchemy import text


_SELECT = """
    SELECT q.inquiry_id, q.created_at, q.user_id, u.email, q.category, q.title, q.body, q.answer,
           q.answered_at, q.is_public, q.product_id, p.product_name
    FROM inquiries q
    JOIN users u ON u.user_id = q.user_id
    LEFT JOIN products p ON p.product_id = q.product_id
"""


def find_inquiries(connection, answered=None, limit=50, offset=0, before_id=None):
    # 최신 문의부터 보여 준다. before_id(마지막으로 받은 문의번호)로 다음 페이지를 받으면
    # 앞쪽 문의에 답변해 답변 대기 목록에서 빠져도 다음 페이지가 밀리거나 누락되지 않는다.
    filters = [{True: "q.answer IS NOT NULL", False: "q.answer IS NULL"}[answered]] if answered is not None else []
    if before_id is not None:
        filters.append("q.inquiry_id < :before_id")
    where = "WHERE " + " AND ".join(filters) if filters else ""
    return [dict(row) for row in connection.execute(text(f"""
        {_SELECT}
        {where}
        ORDER BY q.inquiry_id DESC
        LIMIT :limit OFFSET :offset
    """), {"limit": limit, "offset": offset, "before_id": before_id}).mappings()]


def find_inquiry(connection, inquiry_id):
    row = connection.execute(text(_SELECT + " WHERE q.inquiry_id = :iid"), {"iid": inquiry_id}).mappings().first()
    return dict(row) if row else None


def save_answer(connection, inquiry_id, answer, expected):
    # 관리자가 화면에서 본 기존 답변(없으면 NULL)과 같을 때만 저장해 동시 수정을 막는다.
    # 칼럼 정렬 규칙(utf8mb4_general_ci)은 대소문자·끝 공백을 같게 보므로 BINARY로 바이트 단위 비교한다.
    # <=>는 NULL끼리도 같다고 보므로 첫 답변(기존 답변 없음)도 그대로 처리한다.
    return connection.execute(text("""
        UPDATE inquiries SET answer = :answer, answered_at = CURRENT_TIMESTAMP
        WHERE inquiry_id = :iid AND BINARY answer <=> BINARY :expected
    """), {"iid": inquiry_id, "answer": answer, "expected": expected}).rowcount


def inquiry_exists(connection, inquiry_id):
    return connection.execute(text("SELECT 1 FROM inquiries WHERE inquiry_id = :iid"),
                              {"iid": inquiry_id}).first() is not None
