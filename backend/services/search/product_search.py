from common.search import split_keywords

MIN_GRAM = 2
MAX_GRAM = 12
MIN_FUZZY_LENGTH = 3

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


def fuzzy_search_query(query, include_categories=True):
    words = split_keywords(query)
    if not words or not any(MIN_FUZZY_LENGTH <= len(word) <= MAX_GRAM for word in words):
        return None
    field = "search_all.grams" if include_categories else "search_name.grams"
    def fuzzy(field_name, word):
        return {"fuzzy": {field_name: {"value": word, "fuzziness": 1,
                                        "prefix_length": 1, "max_expansions": 20}}}
    exact_conditions = search_query(query, include_categories)["query"]["bool"]["filter"]
    return {"bool": {
        "must": [fuzzy(field, word) if MIN_FUZZY_LENGTH <= len(word) <= MAX_GRAM else exact_conditions[i]
                 for i, word in enumerate(words)],
        "should": [fuzzy("search_name.grams", word) for word in words
                   if include_categories and MIN_FUZZY_LENGTH <= len(word) <= MAX_GRAM],
    }}
