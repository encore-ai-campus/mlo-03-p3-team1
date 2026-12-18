from sqlalchemy import Connection, text

SEARCH = text("""
    SELECT DISTINCT product_id
    FROM product_search
    WHERE search_text LIKE :pattern ESCAPE '!'
    ORDER BY product_id
    LIMIT :limit
""")


def find_ids(connection: Connection, keyword: str, limit: int) -> list[int]:
    escaped = keyword.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    params = {"pattern": f"%{escaped}%", "limit": limit}
    return list(connection.execute(SEARCH, params).scalars())
