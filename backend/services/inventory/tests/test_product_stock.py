import pytest
from sqlalchemy import text


def test_product_stock_returns_current_stock_for_requested_ids(client, catalog_engine):
    response = client.get("/api/v1/user/products/stock", params={"ids": "1,2,3,999,1"})
    assert response.status_code == 200
    # 매장 재고만 있는 상품(2)과 재고 행이 없는 상품(3)은 0, 없는 상품(999)은 빠진다. JSON 키는 문자열이다.
    assert response.json()["data"] == {"1": 7, "2": 0, "3": 0}
    with catalog_engine.begin() as conn:
        conn.execute(text("UPDATE warehouse_stock SET quantity = 0 WHERE warehouse_id = 'DC-1' AND product_id = 1"))
        conn.execute(text("UPDATE warehouse_stock SET quantity = 2 WHERE warehouse_id = 'RC-1' AND product_id = 1"))
    assert client.get("/api/v1/user/products/stock", params={"ids": "1"}).json()["data"] == {"1": 2}


@pytest.mark.parametrize("ids", ["", "0", "1,,2", "a", "1;2", ",".join(["1"] * 101)])
def test_product_stock_rejects_invalid_or_too_many_ids(client, ids):
    assert client.get("/api/v1/user/products/stock", params={"ids": ids}).status_code == 422
