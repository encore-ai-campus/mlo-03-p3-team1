import json
from decimal import Decimal

import pytest
from sqlalchemy import create_engine, text

from scripts import index_product_search_documents as indexer
from services.search.repositories.product_search_document_repository import build_document, save_documents


@pytest.mark.parametrize(("ingredients", "expected"), [
    ("판테놀, 1,2-헥산다이올, 판테놀", ["판테놀", "1,2-헥산다이올"]),
    (None, []),
])
def test_ingredients_only_extend_the_default_search_fields(ingredients, expected):
    product = {
        "brand_name": "브랜드", "product_name": "수분 토너", "flags": "쿠폰",
        "ingredients": ingredients, "discount_pct": 0, "source_review_count": Decimal("7"),
    }
    document = build_document(product, [])

    assert document["search_name"] == "브랜드수분토너"
    assert document["search_all"] == ["브랜드수분토너", "쿠폰", *expected]
    assert document["source_review_count"] == 7
    assert type(document["source_review_count"]) is int
    assert "ingredients" not in document
    assert not {"rating_pct", "review_count", "review_total", "wishlist_count"} & document.keys()


def test_projection_upsert_serializes_documents_with_their_product_ids():
    class Recorder:
        def execute(self, statement, params):
            self.sql = str(statement)
            self.params = params

    connection = Recorder()
    document = {"product_id": 2, "product_name": "독도 토너"}
    save_documents(connection, [document])

    assert "ON DUPLICATE KEY UPDATE document = VALUES(document)" in connection.sql
    assert connection.params[0]["product_id"] == 2
    assert json.loads(connection.params[0]["document"]) == document


def test_indexer_reads_only_saved_projection_and_preserves_ids(monkeypatch):
    monkeypatch.setattr(indexer, "BATCH_SIZE", 1)
    engine = create_engine("sqlite://")
    documents = [{"product_id": 2, "product_name": "독도 토너", "source_review_count": 3},
                 {"product_id": 9, "source_review_count": 0}]
    stored_documents = [dict(document, rating_pct=95, review_count=1, review_total=2, wishlist_count=3)
                        for document in documents]
    calls = []

    def fake_es(method, path, body=None):
        calls.append((method, path, body))
        if method == "PUT":
            return {"acknowledged": True}
        if path.endswith("/_bulk"):
            action, _ = map(json.loads, body.splitlines())
            return {"errors": False, "items": [{"index": {"_id": action["index"]["_id"], "status": 201}}]}
        if path.endswith("/_count"):
            return {"count": 2}
        return {}

    with engine.begin() as connection:
        connection.execute(text("CREATE TABLE product_search_documents (product_id INTEGER PRIMARY KEY, document TEXT)"))
        connection.execute(text("INSERT INTO product_search_documents VALUES (:id, :doc)"), [
            {"id": document["product_id"], "doc": json.dumps(document)} for document in stored_documents
        ])
        index, total = indexer.index_documents(fake_es, indexer.saved_batches(connection, None))

    assert total == 2
    assert index.startswith("omni-products-projection-")
    batches = [body for _, path, body in calls if path.endswith("/_bulk")]
    assert [list(map(json.loads, body.splitlines())) for body in batches] == [
        [{"index": {"_id": "2"}}, documents[0]],
        [{"index": {"_id": "9"}}, documents[1]],
    ]


def test_indexer_stops_on_bulk_item_failure():
    calls = []

    def fake_es(method, path, body=None):
        calls.append((method, path))
        if method == "PUT":
            return {"acknowledged": True}
        return {"errors": True, "items": [{"index": {"_id": "2", "status": 400}}]}

    with pytest.raises(ValueError, match=r"실패 상품 ID: \['2'\]"):
        indexer.index_documents(fake_es, [[{"product_id": 2, "source_review_count": 0}]])

    assert len(calls) == 2
    assert calls[-1][1].endswith("/_bulk")
