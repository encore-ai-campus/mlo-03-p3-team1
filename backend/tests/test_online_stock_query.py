"""LOT 재고 전환 뒤의 온라인 재고 조회가 필요한 범위만 읽고, 값은 그대로인지 확인한다."""
import pytest
from sqlalchemy import event, text

from common.product_queries import product_select, read_products
from common.stock import shipment_lots
from common.stock.ledger import online_stock
from common.stock.queries import read_stock
from services.product.repositories.catalog_repository import read_catalog, read_stats

CENTER_PRODUCT_LOOKUP = ("FROM warehouse w STRAIGHT_JOIN products p STRAIGHT_JOIN warehouse_lot_stock ws FORCE INDEX (PRIMARY) "
                         "ON ws.warehouse_id = w.warehouse_id AND ws.product_id = p.product_id")


@pytest.fixture
def lot_stock(catalog_engine, monkeypatch):
    """SQLite에서 LOT 재고 쿼리를 실행하고, 실행한 원래 SQL을 모은다."""
    monkeypatch.setattr(shipment_lots, "enabled", lambda *args, **kwargs: True)
    statements = []

    @event.listens_for(catalog_engine, "before_cursor_execute", retval=True)
    def adapt(conn, cursor, statement, parameters, context, executemany):
        statements.append(" ".join(statement.split()))
        return statement.replace("STRAIGHT_JOIN", "JOIN").replace("FORCE INDEX (PRIMARY)", ""), parameters

    with catalog_engine.begin() as conn:
        for sql in (
            "CREATE TABLE warehouse_lot_stock (warehouse_id, product_id, lot_id, quantity)",
            "CREATE TABLE shipment_lot_reserved_stock (warehouse_id, product_id, lot_id, quantity)",
            # 상품 1은 센터 두 곳의 LOT 세 개와 매장 재고가 있고, 상품 2는 매장 재고만 있다.
            """INSERT INTO warehouse_lot_stock VALUES ('DC-1',1,10,5), ('DC-1',1,11,4), ('RC-1',1,10,3),
               ('ST-MA0101',1,10,50), ('ST-MA0101',2,20,9)""",
            "INSERT INTO shipment_lot_reserved_stock VALUES ('DC-1',1,10,2), ('RC-1',1,10,1)",
        ):
            conn.execute(text(sql))
    statements.clear()
    yield catalog_engine, statements
    event.remove(catalog_engine, "before_cursor_execute", adapt)


def stock_sql(statements):
    return next(sql for sql in statements if "warehouse_lot_stock" in sql)


def test_read_stock_subtracts_reservations_and_reads_only_requested_products(lot_stock):
    engine, statements = lot_stock
    with engine.connect() as conn:
        assert read_stock(conn, [1, 2, 3, 999, 1]) == {1: 9, 2: 0, 3: 0}
    sql = stock_sql(statements)
    # 물류센터와 요청한 상품의 조합으로만 LOT 재고를 찾고, 그 뒤에 합산한다.
    assert CENTER_PRODUCT_LOOKUP in sql
    assert "AND p.product_id IN (" in sql.split("GROUP BY ws.product_id")[0]


def test_read_products_matches_the_full_catalog_query(lot_stock):
    engine, statements = lot_stock
    with engine.begin() as conn:
        conn.execute(text("INSERT INTO wishlists (product_id) VALUES (1), (1), (2)"))
        full = {row["id"]: dict(row) for row in conn.execute(text(product_select(conn))).mappings()}
        statements.clear()
        found = {row["id"]: row for row in read_products(conn, [2, 1, 999])}
    assert list(found) == [2, 1]
    assert found[1]["stock"] == 9 and found[2]["stock"] == 0
    for product_id, row in found.items():
        assert {key: row[key] for key in full[product_id]} == full[product_id]
    # 재고·리뷰·찜 집계가 모두 요청한 상품으로 좁혀진다.
    sql = stock_sql(statements)
    assert CENTER_PRODUCT_LOOKUP in sql
    assert "AND p.product_id IN (" in sql.split("GROUP BY ws.product_id")[0]
    assert "FROM reviews WHERE product_id IN (" in sql
    assert "FROM wishlists WHERE product_id IN (" in sql


def test_full_catalog_still_returns_every_product(lot_stock):
    engine, statements = lot_stock
    with engine.connect() as conn:
        products = {row["id"]: row["stock"] for row in read_catalog(conn)["products"]}
        total = conn.scalar(text("SELECT COUNT(*) FROM products"))
    assert len(products) == total
    assert products[1] == 9 and products[2] == 0
    sql = stock_sql(statements)
    assert "FROM warehouse w STRAIGHT_JOIN warehouse_lot_stock ws" in sql
    assert "product_id IN" not in sql


def test_product_stats_reads_one_product_stock(lot_stock):
    engine, statements = lot_stock
    with engine.connect() as conn:
        assert read_stats(conn, 1)["stock"] == 9
    sql = stock_sql(statements)
    assert CENTER_PRODUCT_LOOKUP in sql
    assert "AND p.product_id = ?" in sql.split("GROUP BY ws.product_id")[0]


@pytest.mark.parametrize("lots_enabled", [True, False])
@pytest.mark.parametrize("product_filter", [None, "IN :ids"])
def test_online_stock_reads_the_lot_setting_once(monkeypatch, lots_enabled, product_filter):
    calls = []
    monkeypatch.setattr(shipment_lots, "enabled", lambda connection: calls.append(connection) or lots_enabled)
    connection = object()
    sql = online_stock(connection, product_filter)
    assert calls == [connection]
    # 재고 테이블과 예약 차감은 항상 같은 설정을 따른다.
    assert ("warehouse_lot_stock ws" in sql) is lots_enabled
    assert ("shipment_lot_reserved_stock r" in sql) is lots_enabled
    assert ("ws.quantity - COALESCE(r.quantity, 0)" in sql) is lots_enabled
    assert ("warehouse_stock ws" in sql) is not lots_enabled
