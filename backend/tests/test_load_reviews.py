import sys

import pytest

from scripts import load_reviews
from scripts.generate_reviews import MEMBERS

PRODUCTS = [{"product_id": n, "category_id": 103, "product_name": "온빛 크림 50ml", "sale_price": 1000} for n in (11, 12)]
MEMBER_IDS = {n: 9000 + n for n in range(MEMBERS)}


class Result:
    def __init__(self, rows=(), lastrowid=None, rowcount=0):
        self.rows, self.lastrowid, self.rowcount = rows, lastrowid, rowcount

    def scalars(self):
        return self

    def mappings(self):
        return self

    def all(self):
        return list(self.rows)

    def __iter__(self):
        return iter(self.rows)


class Database:
    """실행된 SQL을 기록하는 가짜 엔진 겸 연결."""

    def __init__(self, first=700, shuffled=False):
        self.calls, self.first, self.shuffled = [], first, shuffled

    def begin(self):
        return self

    connect = begin

    def __enter__(self):
        return self

    def __exit__(self, *_):
        return False

    def execute(self, statement, values=None):
        sql = str(statement)
        self.calls.append((sql, values))
        if sql.startswith("SELECT DISTINCT product_id FROM reviews"):
            return Result([11])
        if "FROM products" in sql:
            return Result(PRODUCTS)
        if "FROM users" in sql and sql.startswith("SELECT"):
            return Result([(77, f"member3@{load_reviews.DOMAIN}")])
        if sql.startswith("SELECT user_id FROM orders"):
            orders = next(v for s, v in self.calls if "INTO orders" in s)
            owners = [v for k, v in orders.items() if k.startswith("user_id")]
            return Result(owners[::-1] if self.shuffled else owners)
        return Result(lastrowid=self.first, rowcount=1)


def rows_of(database, table):
    values = next(v for s, v in database.calls if f"INTO {table} " in s)
    count = sum(key.startswith("user_id") for key in values)
    columns = {key.rstrip("0123456789") for key in values}
    return [{c: values[f"{c}{i}"] for c in columns} for i in range(count)]


def test_targets_only_products_without_reviews():
    assert [p["product_id"] for p in load_reviews.targets(Database())] == [12]


def test_chunk_links_orders_items_and_reviews():
    database = Database()
    assert load_reviews.write_chunk(database, PRODUCTS, MEMBER_IDS) == 40
    orders, items, reviews = (rows_of(database, t) for t in ("orders", "order_items", "reviews"))
    assert [r["order_id"] for r in reviews] == list(range(700, 740))
    key = ("user_id", "order_id", "product_id")
    assert [[r[k] for k in key] for r in items] == [[r[k] for k in key] for r in reviews]
    for order, item, review in zip(orders, items, reviews):
        assert order["stage"] == 3
        assert order["user_id"] == review["user_id"]
        assert order["amount"] == item["quantity"] * item["unit_price"]
        assert order["created_at"] < review["created_at"]
    assert not any("stock" in sql for sql, _ in database.calls)


def test_chunk_stops_when_order_numbers_are_not_consecutive():
    database = Database(shuffled=True)
    with pytest.raises(RuntimeError):
        load_reviews.write_chunk(database, PRODUCTS, MEMBER_IDS)
    assert not any("INTO reviews" in sql for sql, _ in database.calls)


def test_remove_deletes_reviews_first_and_only_own_members():
    database = Database()
    load_reviews.remove(database)
    deletes = [(sql, values) for sql, values in database.calls if sql.startswith("DELETE")]
    assert [sql.split()[2] for sql, _ in deletes] == ["reviews", "order_items", "orders", "users"]
    assert all(values == {"u0": 77} for _, values in deletes)


@pytest.mark.parametrize("action", (["--limit", "1"], ["--all"], ["--remove"], ["--preview", "1"]))
def test_without_apply_nothing_is_written(monkeypatch, action):
    from common.database import connection
    database = Database()
    database.url = type("Url", (), {"host": "h", "database": "d"})
    monkeypatch.setattr(connection, "get_engine", lambda: database)
    monkeypatch.setattr(sys, "argv", ["load_reviews", *action])
    load_reviews.main()
    assert all(sql.startswith("SELECT") for sql, _ in database.calls)
