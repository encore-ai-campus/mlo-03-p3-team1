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
                   review_count AS reviews, image_url AS image, flags
            FROM products ORDER BY product_id
        """),
        "links": rows("""
            SELECT product_id AS id, category_id AS category, display_rank AS position
            FROM product_category_links ORDER BY display_rank, product_id
        """),
    }
