"""리뷰가 없는 상품에 가상 리뷰를 20건씩 넣거나, 넣은 것만 모두 지운다.

backend/에서 실행한다. --apply가 없으면 DB를 바꾸지 않고 계획만 보여 준다.
    python -m scripts.load_reviews --preview 5            # 상품 5개의 리뷰를 화면에 출력
    python -m scripts.load_reviews --limit 100 --apply    # 상품 100개만 적재
    python -m scripts.load_reviews --all --apply          # 남은 상품 모두 적재
    python -m scripts.load_reviews --remove --apply       # 이 도구로 넣은 회원·주문·리뷰만 삭제

상품 묶음마다 커밋하므로 중간에 멈추면 다시 실행해 이어서 넣는다. 재고와 표 구조는 바꾸지 않는다.
"""
import argparse
import secrets
import time
from random import Random

from dotenv import load_dotenv
from sqlalchemy import text

from .generate_reviews import MEMBERS, PER_PRODUCT, reviews_for

DOMAIN = "bulk-reviews.omni.invalid"
CHUNK = 50
FIRST_NAMES = ("촉촉한", "말랑한", "포근한", "느긋한", "반짝이는", "산뜻한", "보송한", "조용한", "부지런한", "달콤한",
               "맑은", "수줍은", "씩씩한", "다정한", "소소한", "싱그러운", "졸린", "행복한", "엉뚱한", "꼼꼼한")
LAST_NAMES = ("하루", "구름", "토끼", "복숭아", "바람", "고양이", "라떼", "오후", "달빛", "참새", "모카", "민트",
              "다람쥐", "자두", "파도", "별이", "두부", "감자", "살구", "유자")


def targets(connection):
    """리뷰가 한 건도 없는 상품. 어느 순서로 멈춰도 분류가 고르게 채워지도록 고정된 순서로 섞는다."""
    reviewed = set(connection.execute(text("SELECT DISTINCT product_id FROM reviews")).scalars())
    rows = connection.execute(text(
        "SELECT product_id, category_id, product_name, sale_price FROM products ORDER BY product_id")).mappings()
    items = [dict(row) for row in rows if row["product_id"] not in reviewed]
    Random("bulk-review:order").shuffle(items)
    return items


def insert(connection, table, rows, ignore=False):
    """한 문장으로 여러 행을 넣고 첫 자동 증가 번호를 돌려준다."""
    columns = list(rows[0])
    values = ", ".join("(" + ", ".join(f":{c}{i}" for c in columns) + ")" for i in range(len(rows)))
    result = connection.execute(
        text(f"INSERT {'IGNORE ' if ignore else ''}INTO {table} ({', '.join(columns)}) VALUES {values}"),
        {f"{c}{i}": row[c] for i, row in enumerate(rows) for c in columns})
    return result.lastrowid


def ensure_members(engine):
    """가상 회원을 준비하고 순번별 회원 번호를 돌려준다. 비밀번호를 아는 사람이 없어 로그인할 수 없다."""
    from argon2 import PasswordHasher
    password = PasswordHasher().hash(secrets.token_urlsafe(32))
    rng = Random("bulk-review:members")
    rows = [{"email": f"member{n}@{DOMAIN}", "password_hash": password,
             "nickname": f"{rng.choice(FIRST_NAMES)}{rng.choice(LAST_NAMES)}{rng.randrange(10, 1000)}",
             "created_at": "2025-11-01 12:00:00"} for n in range(MEMBERS)]
    members = find_members(engine)
    missing = [row for n, row in enumerate(rows) if n not in members]
    for start in range(0, len(missing), 500):
        with engine.begin() as connection:
            insert(connection, "users", missing[start:start + 500], ignore=True)
    members = find_members(engine)
    if len(members) != MEMBERS:
        raise RuntimeError(f"가상 회원이 {MEMBERS}명이어야 하는데 {len(members)}명입니다.")
    return members


def find_members(engine):
    with engine.connect() as connection:
        rows = connection.execute(text("SELECT user_id, email FROM users WHERE email LIKE :email"),
                                  {"email": f"member%@{DOMAIN}"}).all()
    return {int(email.split("@")[0].removeprefix("member")): user_id for user_id, email in rows}


def write_chunk(connection, products, members):
    """주문, 주문 상품, 리뷰를 외래 키 순서대로 넣는다. 부르는 쪽이 한 트랜잭션으로 묶는다."""
    rows = [{**review, "user_id": members[review["member"]], "product_id": product["product_id"],
             "unit_price": product["sale_price"]} for product in products for review in reviews_for(product)]
    first = insert(connection, "orders", [{
        "user_id": r["user_id"], "amount": r["quantity"] * r["unit_price"], "recipient": "가상회원", "postcode": "00000",
        "street": "가상 리뷰 데이터", "detail": "추가 적재", "stage": 3, "created_at": r["ordered_at"]} for r in rows])
    # 번호는 DB가 매기므로 같은 시각의 실제 주문과 겹치지 않는다. 연속으로 받았는지 회원 순서로 확인한다.
    owners = connection.execute(text(
        "SELECT user_id FROM orders WHERE order_id BETWEEN :first AND :last ORDER BY order_id"),
        {"first": first, "last": first + len(rows) - 1}).scalars().all()
    if list(owners) != [r["user_id"] for r in rows]:
        raise RuntimeError("주문 번호가 연속되지 않아 이 묶음을 취소합니다.")
    for number, row in enumerate(rows, first):
        row["order_id"] = number
    insert(connection, "order_items", [{**{c: r[c] for c in ("user_id", "order_id", "product_id", "quantity", "unit_price")},
                                        "created_at": r["ordered_at"]} for r in rows])
    insert(connection, "reviews", [{c: r[c] for c in ("user_id", "order_id", "product_id", "stars", "body", "created_at")}
                                   for r in rows])
    return len(rows)


def load(engine, products, pause):
    members, began, total = ensure_members(engine), time.perf_counter(), 0
    for start in range(0, len(products), CHUNK):
        with engine.begin() as connection:
            total += write_chunk(connection, products[start:start + CHUNK], members)
        done = min(start + CHUNK, len(products))
        if done % 1000 == 0 or done == len(products):
            print(f"상품 {done:,}개, 리뷰 {total:,}건 ({time.perf_counter() - began:.0f}초)", flush=True)
        time.sleep(pause)  # 리뷰 CDC가 따라올 시간을 준다.


def remove(engine):
    # 외래 키로 함께 지워진 행은 binlog에 남지 않아 MongoDB 복제본이 그대로 남는다. 리뷰부터 직접 지운다.
    ids = sorted(find_members(engine).values())
    counts = {}
    for table in ("reviews", "order_items", "orders", "users"):
        for start in range(0, len(ids), 50):
            chunk = ids[start:start + 50]
            marks = ", ".join(f":u{i}" for i in range(len(chunk)))
            with engine.begin() as connection:
                deleted = connection.execute(text(f"DELETE FROM {table} WHERE user_id IN ({marks})"),
                                             {f"u{i}": user_id for i, user_id in enumerate(chunk)}).rowcount
            counts[table] = counts.get(table, 0) + deleted
    return counts


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--preview", type=int, metavar="N", help="상품 N개의 리뷰를 출력")
    action.add_argument("--limit", type=int, metavar="N", help="상품 N개만 적재")
    action.add_argument("--all", action="store_true", help="남은 상품 모두 적재")
    action.add_argument("--remove", action="store_true", help="이 도구로 넣은 데이터만 삭제")
    parser.add_argument("--pause", type=float, default=0.5, help="묶음 사이에 쉬는 시간(초)")
    parser.add_argument("--apply", action="store_true", help="실제로 DB를 변경")
    args = parser.parse_args()
    if min(args.preview or 1, args.limit or 1) < 1 or 0 in (args.preview, args.limit):
        parser.error("상품 수는 1 이상이어야 합니다.")
    from common.database.connection import get_engine
    load_dotenv()
    engine = get_engine()
    print(f"대상 DB {engine.url.host}/{engine.url.database}, 가상 회원 {len(find_members(engine)):,}명")
    if args.remove:
        print(remove(engine) if args.apply else "--apply를 붙이면 가상 회원과 그 주문·리뷰를 삭제합니다.")
        return
    with engine.connect() as connection:
        items = targets(connection)
    if args.preview:
        for product in items[:args.preview]:
            print(f"\n■ {product['product_id']} {product['product_name']}")
            for row in reviews_for(product):
                print(f"  {'★' * row['stars']:<5} {row['created_at']:%Y-%m-%d}  " + row["body"].replace("\n", " / "))
        return
    chosen = items if args.all else items[:args.limit]
    print(f"리뷰 없는 상품 {len(items):,}개 중 {len(chosen):,}개, 리뷰 {len(chosen) * PER_PRODUCT:,}건")
    if args.apply:
        load(engine, chosen, args.pause)


if __name__ == "__main__":
    main()
