import json
from unittest.mock import Mock

import pytest
from sqlalchemy import create_engine, text
from sqlalchemy.exc import IntegrityError

from app.main import app
from common.core.config import get_settings
from common.database.dependencies import get_db_engine
from services.product.repositories.catalog_repository import DISCLOSURE_FIELDS
from services.product.schemas.product import ProductDisclosure
from services.product.services import product_service

BASE = "/api/v1/admin/products"
HEADERS = {"X-Admin-Token": "test-token"}
DISCLOSURE = {field: f"{field} 값" for field in DISCLOSURE_FIELDS} | {
    "ingredients": "정제수, 글리세린", "customer_service_phone": "070-1234-5678"}
BODY = dict(source_goods_no="CODE-1", product_name="토너", brand_name="브랜드", category_id=101,
            list_price=12000, sale_price=9900, warehouse_id="DC-01", quantity=12, disclosure=DISCLOSURE)


def create_catalog(engine):
    with engine.begin() as conn:
        for sql in [
            "CREATE TABLE product_categories (category_id, category_name, parent_id, depth, sort_order)",
            "INSERT INTO product_categories VALUES (100,'스킨케어',NULL,1,1),(101,'토너',100,2,1)",
            "CREATE TABLE warehouse (warehouse_id, name, facility_type)",
            "INSERT INTO warehouse VALUES ('DC-01','서울센터','중앙 물류센터'), ('ST','매장','오프라인 매장')",
            """CREATE TABLE products (product_id INTEGER PRIMARY KEY, source, source_goods_no,
                product_name, brand_name, category_id, list_price, sale_price, image_url, flags,
                collected_at, UNIQUE(source, source_goods_no))""",
            "CREATE TABLE product_category_links (product_id, category_id, collected_at)",
            f"CREATE TABLE product_disclosures (product_id PRIMARY KEY, {', '.join(DISCLOSURE_FIELDS)}, "
            "origin DEFAULT 'GENERATED')",
            "CREATE TABLE product_stock (product_id PRIMARY KEY, quantity)",
            "CREATE TABLE warehouse_stock (warehouse_id, product_id, quantity)",
            "CREATE TABLE stock_movements (warehouse_id, product_id, quantity, reason, order_id)",
        ]:
            conn.execute(text(sql))


@pytest.fixture
def catalog(tmp_path, monkeypatch):
    engine = create_engine(f"sqlite:///{tmp_path / 'catalog.db'}")
    create_catalog(engine)
    app.dependency_overrides[get_db_engine] = lambda: engine
    monkeypatch.setenv("ADMIN_API_TOKEN", "test-token")
    get_settings.cache_clear()
    kafka = Mock()
    monkeypatch.setattr(product_service, "producer", lambda: kafka)
    yield engine, kafka
    get_settings.cache_clear()
    engine.dispose()


@pytest.mark.parametrize("qty", [0, 12])
def test_registration(client, catalog, qty):
    engine, kafka = catalog
    choices = client.get(BASE + "/options", headers=HEADERS).json()["data"]
    assert choices["centers"] == [{"warehouse_id": "DC-01", "name": "서울센터"}]
    assert choices["categories"][0]["category_id"] == 101

    def check_committed(topic, key, value):
        assert topic == "add_product" and key == b"1"
        event = json.loads(value)
        assert event["product_name"] == "토너"
        assert event["disclosure"] == DISCLOSURE
        assert "disclosure_id" not in event and not set(DISCLOSURE_FIELDS) & set(event)
        with engine.connect() as c:
            assert c.execute(text("SELECT product_id, category_id FROM product_category_links")).all() == [(1, 101)]
            saved = c.execute(text("SELECT * FROM product_disclosures")).mappings().one()
            assert dict(saved) == {"product_id": 1, **DISCLOSURE, "origin": "ADMIN"}
            assert c.execute(text("SELECT * FROM product_stock")).all() == [(1, qty)]
            assert c.execute(text("SELECT * FROM warehouse_stock")).all() == [("DC-01", 1, qty)]
            assert c.execute(text("SELECT quantity, reason FROM stock_movements")).all() == (
                [(qty, "입고")] if qty else [])
        return Mock()

    kafka.send.side_effect = check_committed
    response = client.post(BASE, headers=HEADERS, json={**BODY, "quantity": qty})
    assert response.status_code == 201
    assert response.json()["data"] == {"product_id": 1, "published": True}
    assert client.post(BASE, headers=HEADERS, json=BODY).status_code == 409
    kafka.send.assert_called_once()


def test_failure_and_retry(client, catalog):
    engine, kafka = catalog
    kafka.send.return_value.get.side_effect = TimeoutError
    assert client.post(BASE, headers=HEADERS, json=BODY).json()["data"] == {"product_id": 1, "published": False}
    kafka.send.return_value.get.side_effect = None
    assert client.post(BASE + "/1/publish", headers=HEADERS).json()["data"]["published"]
    assert client.post(BASE + "/2/publish", headers=HEADERS).status_code == 404
    assert kafka.send.call_count == 2
    first, retry = (json.loads(call.kwargs["value"]) for call in kafka.send.call_args_list)
    assert first == retry and retry["disclosure"] == DISCLOSURE
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM stock_movements")).scalar_one() == 1


def test_rollback(client, catalog, monkeypatch):
    engine, kafka = catalog
    monkeypatch.setattr(product_service.products, "verified_product", lambda *_: None)
    assert client.post(BASE, headers=HEADERS, json=BODY).status_code == 409
    with engine.connect() as conn:
        for table in ("products", "product_category_links", "product_disclosures", "product_stock", "warehouse_stock", "stock_movements"):
            assert conn.execute(text(f"SELECT COUNT(*) FROM {table}")).scalar_one() == 0
    kafka.send.assert_not_called()


def test_disclosure_failure_rolls_back_product(client, catalog):
    engine, kafka = catalog
    with engine.begin() as conn:
        conn.execute(text("CREATE TRIGGER reject BEFORE INSERT ON product_disclosures "
                          "BEGIN SELECT RAISE(ABORT, 'disclosure rejected'); END"))
    with pytest.raises(IntegrityError, match="disclosure rejected"):
        client.post(BASE, headers=HEADERS, json=BODY)
    with engine.connect() as conn:
        assert conn.execute(text("SELECT COUNT(*) FROM products")).scalar_one() == 0
    kafka.send.assert_not_called()


def test_republish_product_without_disclosure(client, catalog):
    engine, kafka = catalog
    client.post(BASE, headers=HEADERS, json=BODY)
    with engine.begin() as conn:
        conn.execute(text("DELETE FROM product_disclosures"))
    assert client.post(BASE + "/1/publish", headers=HEADERS).json()["data"]["published"]
    assert json.loads(kafka.send.call_args.kwargs["value"])["disclosure"] is None


def test_disclosure_schema_matches_columns():
    assert tuple(ProductDisclosure.model_fields) == DISCLOSURE_FIELDS


def test_post_commit_verification_failure(client, catalog, monkeypatch):
    engine, kafka = catalog
    verify = Mock(side_effect=[{"product_id": 1}, None])
    monkeypatch.setattr(product_service.products, "verified_product", verify)
    response = client.post(BASE, headers=HEADERS, json=BODY)
    assert response.json()["data"] == {"product_id": 1, "published": False}
    kafka.send.assert_not_called()
    with engine.connect() as conn:
        assert conn.execute(text("SELECT quantity FROM product_stock")).scalar_one() == 12


def test_rejections(client, catalog):
    _, kafka = catalog
    assert client.get(BASE + "/options").status_code == 401
    assert client.post(BASE, json=BODY).status_code == 401
    assert client.post(BASE + "/1/publish").status_code == 401
    for change in [dict(warehouse_id="ST"), dict(category_id=100)]:
        assert client.post(BASE, headers=HEADERS, json={**BODY, **change}).status_code == 400
    for change in [dict(quantity=-1), dict(sale_price=13000), dict(product_name=" "), dict(image_url="bad"),
                   dict(disclosure=None), dict(disclosure={**DISCLOSURE, "ingredients": " "}),
                   dict(disclosure={**DISCLOSURE, "customer_service_phone": "0" * 31}),
                   dict(disclosure={k: v for k, v in DISCLOSURE.items() if k != "directions"}),
                   dict(disclosure={**DISCLOSURE, "origin": "GENERATED"})]:
        assert client.post(BASE, headers=HEADERS, json={**BODY, **change}).status_code == 422
    kafka.send.assert_not_called()
