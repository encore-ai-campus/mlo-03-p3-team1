import json
from collections import defaultdict

from sqlalchemy import bindparam, text

PRODUCTS = text("""
    SELECT p.product_id, p.category_id, p.brand_name, p.product_name,
           p.list_price, p.sale_price, p.rating_pct, p.review_count, p.flags, p.image_url,
           d.ingredients,
           COALESCE(p.review_count, 0) +
               (SELECT COUNT(*) FROM reviews r WHERE r.product_id = p.product_id) AS review_total,
           (SELECT COUNT(*) FROM wishlists w WHERE w.product_id = p.product_id) AS wishlist_count,
           COALESCE(GREATEST(0, ROUND(100 * (1 - p.sale_price / NULLIF(p.list_price, 0)))), 0)
               AS discount_pct
    FROM products p
    LEFT JOIN product_disclosures d USING (product_id)
    WHERE p.product_id IN :product_ids
    ORDER BY p.product_id
""").bindparams(bindparam("product_ids", expanding=True))

CATEGORIES = text("""
    SELECT pc.product_id, c.category_id, c.parent_id, c.category_name,
           parent.category_name AS parent_name, l.category_id AS linked_category_id, l.display_rank
    FROM (
        SELECT product_id, category_id FROM products WHERE product_id IN :product_ids
        UNION
        SELECT product_id, category_id FROM product_category_links WHERE product_id IN :product_ids
    ) pc
    JOIN product_categories c USING (category_id)
    LEFT JOIN product_categories parent ON parent.category_id = c.parent_id
    LEFT JOIN product_category_links l ON l.product_id = pc.product_id AND l.category_id = pc.category_id
    ORDER BY pc.product_id, l.display_rank, c.category_id
""").bindparams(bindparam("product_ids", expanding=True))

UPSERT = text("""
    INSERT INTO product_search_documents (product_id, document)
    VALUES (:product_id, :document)
    ON DUPLICATE KEY UPDATE document = VALUES(document)
""")

SAVED_DOCUMENTS = text("""
    SELECT product_id, document
    FROM product_search_documents
    WHERE product_id > :after_id
    ORDER BY product_id LIMIT :batch_size
""")


def normalize(value):
    return value.lower().replace(" ", "")


def build_document(product, categories):
    document = dict(product)
    ingredients = (document.pop("ingredients", None) or "").split(", ")
    ingredient_names = [normalize(name.strip()) for name in ingredients if name.strip()]
    links = [
        {"category_id": row["category_id"], "display_rank": row["display_rank"]}
        for row in categories if row["linked_category_id"] is not None
    ]
    search_name = normalize(product["brand_name"] + product["product_name"])
    category_names = [normalize((row["parent_name"] or "") + row["category_name"]) for row in categories]
    category_ids = sorted({
        value for row in categories for value in (row["category_id"], row["parent_id"])
        if value is not None
    })
    ranks = [link["display_rank"] for link in links if link["display_rank"] is not None]
    rating_pct = product["rating_pct"]
    return dict(
        document,
        rating_pct=float(rating_pct) if rating_pct is not None else None,
        review_total=int(product["review_total"]),
        discount_pct=int(product["discount_pct"]),
        product_category_links=links,
        search_name=search_name,
        search_all=list(dict.fromkeys([
            search_name, *category_names, normalize(product["flags"] or ""), *ingredient_names,
        ])),
        category_ids=category_ids,
        display_rank=min(ranks, default=99999),
    )


def read_documents(connection, product_ids):
    if not product_ids:
        return []
    params = {"product_ids": product_ids}
    products = connection.execute(PRODUCTS, params).mappings().all()
    categories = defaultdict(list)
    for row in connection.execute(CATEGORIES, params).mappings():
        categories[row["product_id"]].append(row)
    return [build_document(product, categories[product["product_id"]]) for product in products]


def read_document(connection, product_id):
    documents = read_documents(connection, [product_id])
    if not documents:
        raise ValueError(f"Product ID {product_id} does not exist")
    return documents[0]


def save_documents(connection, documents):
    if documents:
        connection.execute(UPSERT, [
            {"product_id": document["product_id"], "document": json.dumps(document, ensure_ascii=False)}
            for document in documents
        ])


def read_saved_documents(connection, after_id, batch_size):
    rows = connection.execute(SAVED_DOCUMENTS, {"after_id": after_id, "batch_size": batch_size})
    return [decode_document(product_id, document) for product_id, document in rows]


def read_saved_document(connection, product_id):
    row = connection.execute(text("""
        SELECT product_id, document FROM product_search_documents WHERE product_id = :product_id
    """), {"product_id": product_id}).one_or_none()
    if row is None:
        raise ValueError(f"Product ID {product_id} is missing from product_search_documents")
    return decode_document(*row)


def decode_document(product_id, payload):
    document = json.loads(payload)
    if not isinstance(document, dict) or document.get("product_id") != product_id:
        raise ValueError(f"Search document ID does not match product ID {product_id}")
    return document
