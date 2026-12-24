def literal_contains_pattern(value: str) -> str:
    escaped = value.replace("!", "!!").replace("%", "!%").replace("_", "!_")
    return f"%{escaped}%"


KEYWORD_LIMIT = 10


def split_keywords(query: str) -> list[str]:
    """검색어를 띄어쓰기로 나눠 소문자로 돌려준다. 앞에서부터 최대 10단어만 쓴다."""
    return [word.lower() for word in query.split()][:KEYWORD_LIMIT]
