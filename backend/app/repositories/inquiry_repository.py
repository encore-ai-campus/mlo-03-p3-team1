# 1:1 문의·상품 Q&A(inquiries) 관련 SQL을 SQLAlchemy text()로 작성하고 전달받은 연결에서 실행합니다.
# 답변은 answer 칼럼 하나에 저장하며, 값이 있으면 답변 완료입니다.
from sqlalchemy import text


def find_inquiries(connection, answered=None, limit=50, offset=0):
    answered_filter = {True: "WHERE q.answer IS NOT NULL", False: "WHERE q.answer IS NULL"}.get(answered, "")
    return [dict(row) for row in connection.execute(text(f"""
        SELECT q.inquiry_id, q.created_at, q.user_id, u.email, q.category, q.title, q.body, q.answer,
               q.product_id, p.product_name
        FROM inquiries q
        JOIN users u ON u.user_id = q.user_id
        LEFT JOIN products p ON p.product_id = q.product_id
        {answered_filter}
        ORDER BY q.answer IS NOT NULL, q.inquiry_id DESC
        LIMIT :limit OFFSET :offset
    """), {"limit": limit, "offset": offset}).mappings()]


def save_answer(connection, inquiry_id, answer, expected):
    # 관리자가 화면에서 본 기존 답변(없으면 NULL)과 같을 때만 저장해 동시 수정을 막는다.
    return connection.execute(text("""
        UPDATE inquiries SET answer = :answer
        WHERE inquiry_id = :iid AND answer <=> :expected
    """), {"iid": inquiry_id, "answer": answer, "expected": expected}).rowcount


def inquiry_exists(connection, inquiry_id):
    return connection.execute(text("SELECT 1 FROM inquiries WHERE inquiry_id = :iid"),
                              {"iid": inquiry_id}).first() is not None
