# 회원 계정과 저장 정보를 바꾸는 SQL입니다. 첫 인자는 common.member.repository.Members입니다.
from sqlalchemy import bindparam, text

from common.core.exceptions import ConflictException, InvalidRequestException
from common.order_progress import FINAL_STAGE
from common.stock.queries import STORE_TYPE


def find(member, email):
    return member.run("SELECT user_id,password_hash FROM users WHERE email=:email",
                    email=email).first()


def current_credentials(member):
    return member.run("SELECT user_id,password_hash FROM users WHERE user_id=:uid").first()


def start(member, uid, token, old):
    member.uid = uid
    member.run("DELETE FROM user_sessions WHERE token_hash=:old OR expires_at<=UNIX_TIMESTAMP()", old=old)
    member.run("""INSERT INTO user_sessions(user_id,token_hash,expires_at)
                VALUES(:uid,:token,UNIX_TIMESTAMP()+28800)""", token=token)
    member.event("로그인 · 회원 인증")


def end(member, token):
    member.run("DELETE FROM user_sessions WHERE token_hash=:token", token=token)


def withdraw(member):
    # 회원을 지우면 주문·결제·클레임도 함께 지워지므로, 끝나지 않은 주문이 있으면 거절한다.
    # 결제도 회원 행을 먼저 잠근다. 같은 행을 잠근 뒤 주문을 잠금 읽기로 확인해야 동시에 들어온 주문을 놓치지 않는다.
    member.run("SELECT user_id FROM users WHERE user_id=:uid FOR UPDATE")
    if member.run("""
        SELECT o.order_id FROM orders o LEFT JOIN order_claims c USING(user_id,order_id)
        WHERE o.user_id=:uid AND (c.status='신청' OR (c.claim_type IS NULL AND o.stage<:final))
        LIMIT 1 FOR UPDATE
    """, final=FINAL_STAGE).first():
        raise ConflictException("배송이 끝나지 않았거나 반품·교환을 처리 중인 주문이 있어 탈퇴할 수 없어요. "
                                "처리가 끝난 뒤 다시 시도해 주세요.", "ORDER_IN_PROGRESS")
    member.run("DELETE FROM users WHERE user_id=:uid")


def check_stores(member, ids):
    # 새로 저장하는 매장 ID가 DB의 오프라인 매장인지 확인한다. 없는 매장은 외래 키 오류(500) 대신 400으로 알린다.
    ids = set(ids)
    if not ids:
        return
    found = set(member.db.execute(text("""
        SELECT warehouse_id FROM warehouse WHERE warehouse_id IN :ids AND facility_type=:kind
    """).bindparams(bindparam("ids", expanding=True)), {"ids": sorted(ids), "kind": STORE_TYPE}).scalars())
    if ids - found:
        raise InvalidRequestException("매장 정보가 바뀌었어요. 새로고침한 뒤 매장을 다시 선택해 주세요.")


def preferences(member, data):
    current = member.saved_items()
    check_stores(member, (set(data.favorites) - set(current["favorites"]))
                      | ({a.store for a in data.alerts} - {a["store"] for a in current["alerts"]}))
    nickname, preferred = member.run("SELECT nickname,preferred_store_id FROM users WHERE user_id=:uid").one()
    # 기본 매장은 요청에서 빠져 있어도 관심 매장에 남긴다.
    favorites = set(data.favorites) | ({preferred} if preferred else set())
    if data.name != nickname:
        member.run("UPDATE users SET nickname=:name WHERE user_id=:uid", name=data.name)
        member.event("회원정보 수정")
    if current["addresses"] != [a.model_dump() for a in data.addresses]:
        member.run("DELETE FROM user_addresses WHERE user_id=:uid")
        for seq, address in enumerate(data.addresses):
            member.run("""INSERT INTO user_addresses(user_id,seq,recipient,postcode,street,detail)
                        VALUES(:uid,:seq,:recipient,:zip,:street,:detail)""",
                     seq=seq, **address.model_dump())
        member.event("배송지 변경")
    for pid in current["cart"].keys() - data.cart.keys():
        member.run("DELETE FROM cart_items WHERE user_id=:uid AND product_id=:pid", pid=pid)
    for pid, qty in data.cart.items():
        if current["cart"].get(pid) != qty:
            member.run("""INSERT INTO cart_items(user_id,product_id,quantity) VALUES(:uid,:pid,:qty)
                        ON DUPLICATE KEY UPDATE quantity=:qty""", pid=pid, qty=qty)
    for old, new, table, column in (
        (set(current["likes"]), set(data.likes), "wishlists", "product_id"),
        (set(current["favorites"]), favorites, "user_favorite_stores", "store_id"),
    ):
        # 테이블 및 컬럼명은 위 고정 목록으로만 결정한다.
        for key in old-new:
            member.run(f"DELETE FROM {table} WHERE user_id=:uid AND {column}=:key", key=key)
        for key in new-old:
            member.run(f"INSERT INTO {table}(user_id,{column}) VALUES(:uid,:key)", key=key)
    old = {(a["id"], a["store"]) for a in current["alerts"]}
    new = {(a.id, a.store) for a in data.alerts}
    for pid, store in old-new:
        member.run("""DELETE FROM restock_alerts WHERE user_id=:uid AND product_id=:pid
                    AND store_id=:store""", pid=pid, store=store)
    for pid, store in new-old:
        member.run("""INSERT INTO restock_alerts(user_id,product_id,store_id)
                    VALUES(:uid,:pid,:store)""", pid=pid, store=store)


def profile(member, data):
    if data.preferred_store_id:
        check_stores(member, [data.preferred_store_id])
    member.run("""UPDATE users SET nickname=:name, age=:age, gender=:gender,
                preferred_store_id=:store WHERE user_id=:uid""",
             name=data.name.strip(), age=data.age, gender=data.gender, store=data.preferred_store_id)
    if data.preferred_store_id:
        member.run("""INSERT INTO user_favorite_stores(user_id,store_id) VALUES(:uid,:store)
                    ON DUPLICATE KEY UPDATE store_id=:store""", store=data.preferred_store_id)
    member.event("회원정보 수정")


def change_password(member, password_hash):
    member.run("UPDATE users SET password_hash=:value WHERE user_id=:uid", value=password_hash)
    member.run("DELETE FROM user_sessions WHERE user_id=:uid")
    member.event("비밀번호 변경")
