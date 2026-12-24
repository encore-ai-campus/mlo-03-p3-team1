from common.search import split_keywords

MIN_GRAM = 2
MAX_GRAM = 12

def search_query(query, include_categories=True):
    field = "search_all" if include_categories else "search_name"
    conditions = []
    for word in split_keywords(query):
        if MIN_GRAM <= len(word) <= MAX_GRAM:
            conditions.append({"term": {f"{field}.grams": word}})
        else:
            literal = word.replace("\\", "\\\\").replace("*", "\\*").replace("?", "\\?")
            conditions.append({"wildcard": {field: {"value": f"*{literal}*"}}})
    return {
        "size": 1,
        "_source": ["product_id"],
        "query": {"bool": {"filter": conditions}} if conditions else {"match_none": {}},
        "sort": [{"display_rank": "asc"}, {"product_id": "asc"}],
    }
