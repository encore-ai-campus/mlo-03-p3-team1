# 회원의 리뷰와 문의 작성 SQL입니다. 첫 인자는 common.member.repository.Members입니다.
from common.core.exceptions import ConflictException, InvalidRequestException


def review(member, data):
    if data.remove:
        member.run("""DELETE FROM reviews WHERE user_id=:uid AND order_id=:oid AND product_id=:pid""",
                 oid=data.order, pid=data.id)
        return
    if data.edit:
        result = member.run("""UPDATE reviews SET stars=:stars, body=:body
                             WHERE user_id=:uid AND order_id=:oid AND product_id=:pid""",
                          oid=data.order, pid=data.id, stars=data.stars, body=data.body)
        if not result.rowcount:
            raise ConflictException("수정할 리뷰를 찾을 수 없어요. 새로고침해 주세요.")
        return
    if not member.run("""INSERT INTO reviews(user_id,order_id,product_id,stars,body)
        SELECT user_id,order_id,product_id,:stars,:body FROM orders
        JOIN order_items USING(user_id,order_id) LEFT JOIN order_claims USING(user_id,order_id)
        WHERE user_id=:uid AND order_id=:oid AND product_id=:pid AND stage=3 AND claim_type IS NULL
        """, oid=data.order, pid=data.id, stars=data.stars, body=data.body).rowcount:
        raise InvalidRequestException("배송 완료된 주문을 확인해 주세요.")


def inquiry(member, data):
    member.run("""INSERT INTO inquiries(user_id,product_id,title,body,category,is_public)
                VALUES(:uid,:product,:title,:body,:category,:public)""",
             product=data.product, title=data.title, body=data.body, category=data.category,
             public=bool(data.public and data.product))
