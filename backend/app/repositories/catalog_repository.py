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


SEARCH_TERM_LIMIT = 10


def _compact(column):
    # 화면 검색과 같이 대소문자와 띄어쓰기를 무시하고 비교한다.
    return f"REPLACE(LOWER(COALESCE({column}, '')), ' ', '')"


def _term_condition(name):
    like = f" LIKE :{name} ESCAPE '!'"
    return f"""(
        {_compact('p.product_name')}{like}
        OR {_compact('p.brand_name')}{like}
        OR {_compact('p.flags')}{like}
        OR EXISTS (
            SELECT 1 FROM product_categories c
            LEFT JOIN product_categories g ON g.category_id = c.parent_id
            WHERE (c.category_id = p.category_id OR c.category_id IN (
                SELECT category_id FROM product_category_links WHERE product_id = p.product_id))
              AND ({_compact('c.category_name')}{like} OR {_compact('g.category_name')}{like})
        )
    )"""


def search_product_ids(connection, keyword):
    """상품명·브랜드·혜택 표시·진열 분류(대분류/소분류) 중 하나에 검색어가 들어 있는 상품 ID를 돌려준다.

    공백으로 나눈 검색어는 모두 일치해야 한다(AND). 각 단어는 서로 다른 항목에서 일치해도 된다.
    """
    terms = [t.lower() for t in keyword.split()][:SEARCH_TERM_LIMIT]
    if not terms:
        return []
    params = {}
    conditions = []
    for i, term in enumerate(terms):
        escaped = term.replace("!", "!!").replace("%", "!%").replace("_", "!_")
        params[f"t{i}"] = f"%{escaped}%"
        conditions.append(_term_condition(f"t{i}"))
    sql = "SELECT p.product_id AS id FROM products p WHERE " + " AND ".join(conditions) + " ORDER BY p.product_id"
    return [row.id for row in connection.execute(text(sql), params)]
