from sqlalchemy import text

from ..common.search import literal_contains_pattern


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


def search_product_ids(connection, keyword, include_categories, pagination, sort, category_id, brand):
    source = """
        FROM products p
        WHERE (LOWER(REPLACE(CONCAT_WS('', p.brand_name, p.product_name), ' ', '')) LIKE :pattern ESCAPE '!'
           OR (:include_categories AND EXISTS (
                SELECT 1
                FROM product_categories c
                LEFT JOIN product_categories parent ON parent.category_id = c.parent_id
                WHERE (
                    c.category_id = p.category_id OR EXISTS (
                        SELECT 1 FROM product_category_links l
                        WHERE l.product_id = p.product_id AND l.category_id = c.category_id
                    )
                )
                AND LOWER(REPLACE(CONCAT_WS('', parent.category_name, c.category_name), ' ', '')) LIKE :pattern ESCAPE '!'
            )))
        AND (:brand IS NULL OR p.brand_name = :brand)
        AND (:category_id IS NULL OR EXISTS (
            SELECT 1 FROM product_categories c
            WHERE (c.category_id = :category_id OR c.parent_id = :category_id)
              AND (c.category_id = p.category_id OR EXISTS (
                  SELECT 1 FROM product_category_links l
                  WHERE l.product_id = p.product_id AND l.category_id = c.category_id
              ))
        ))
    """
    params = {"pattern": literal_contains_pattern(keyword), "include_categories": include_categories,
              "brand": brand, "category_id": category_id, "page_size": pagination.page_size,
              "offset": pagination.offset, "sort": sort}
    total = connection.scalar(text("SELECT COUNT(*) " + source), params)
    order = """
        ORDER BY
          CASE WHEN :sort = 'rank' THEN COALESCE((
              SELECT MIN(l.display_rank) FROM product_category_links l
              WHERE l.product_id = p.product_id
          ), 99999) END,
          CASE WHEN :sort = 'low' THEN p.sale_price END,
          CASE WHEN :sort = 'high' THEN p.sale_price END DESC,
          CASE WHEN :sort = 'sale' THEN COALESCE(GREATEST(0,
              ROUND(100 * (1 - p.sale_price / NULLIF(p.list_price, 0)))), 0) END DESC,
          CASE WHEN :sort = 'new' THEN p.product_id END DESC,
          p.product_id
        LIMIT :page_size OFFSET :offset
    """
    ids = list(connection.execute(text("SELECT p.product_id " + source + order), params).scalars())
    return pagination.result(ids, total)
