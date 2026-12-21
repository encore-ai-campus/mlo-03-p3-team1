from sqlalchemy import text


def read_catalog(connection):
    def rows(sql):
        return [dict(row) for row in connection.execute(text(sql)).mappings()]

    return {
        "categories": rows("""
            SELECT category_id AS id, parent_id AS parent, category_name AS name
            FROM product_categories ORDER BY sort_order, category_id
        """),
        "products": rows("""
            SELECT product_id AS id, category_id AS category, brand_name AS brand,
                   product_name AS name, list_price AS list, sale_price AS price,
                   CAST(COALESCE(review_count,0)+COALESCE(r.total,0) AS UNSIGNED) AS reviews,
                   COALESCE(w.total,0) AS likes, image_url AS image, flags
            FROM products
            LEFT JOIN (SELECT product_id,COUNT(*) total FROM reviews GROUP BY product_id) r USING(product_id)
            LEFT JOIN (SELECT product_id,COUNT(*) total FROM wishlists GROUP BY product_id) w USING(product_id)
            ORDER BY product_id
        """),
        "links": rows("""
            SELECT product_id AS id, category_id AS category, display_rank AS position
            FROM product_category_links ORDER BY display_rank, product_id
        """),
    }


def read_stats(connection, pid):
    row = connection.execute(text("""
        SELECT CAST(COALESCE(p.review_count,0)+(SELECT COUNT(*) FROM reviews WHERE product_id=:pid) AS UNSIGNED) AS reviews,
               (SELECT COUNT(*) FROM wishlists WHERE product_id=:pid) AS likes
        FROM products p WHERE p.product_id=:pid
    """), {"pid":pid}).mappings().first()
    return dict(row) if row else None
