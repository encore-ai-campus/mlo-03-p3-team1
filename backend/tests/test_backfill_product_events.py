from scripts.backfill_product_events import DISCLOSURE_FIELDS, event_value, plans


def row(product_id, disclosure_id):
    return {
        "product_id": product_id, "source": "OLIVEYOUNG", "source_goods_no": str(product_id),
        "brand_name": "브랜드", "product_name": "립 제품", "category_id": 101,
        "list_price": 10000, "sale_price": 9000,
        "image_url": f"https://www.omni.o-r.kr/product-images/product_{product_id:06d}.jpg",
        "flags": None, "disclosure_id": disclosure_id,
        **{field: field for field in DISCLOSURE_FIELDS},
    }


def test_event_value_matches_add_product_shape_and_preserves_image_url():
    value = event_value(row(7, 7))
    assert value["product_id"] == 7
    assert value["image_url"].endswith("product_000007.jpg")
    assert value["disclosure"] == {field: field for field in DISCLOSURE_FIELDS}
    assert "topic" not in value
    assert "offset" not in value


def test_missing_disclosure_and_changed_event():
    value = event_value(row(8, None))
    assert value["disclosure"] is None
    all_values, changed = plans([row(8, None)], {8: {**value, "image_url": "old-url"}})
    assert all_values == [value]
    assert changed == [value]


def test_unchanged_event_is_skipped():
    value = event_value(row(9, 9))
    _, changed = plans([row(9, 9)], {9: value})
    assert changed == []
