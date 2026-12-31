"""Read-only ES product search; inventory remains in MariaDB."""
import os
import re
from decimal import Decimal, ROUND_HALF_UP

from common.core.exceptions import AppException, InvalidRequestException
from common.search import split_keywords

from ..elasticsearch import es_request
from ..product_search import fuzzy_search_query, search_query


class SearchUnavailable(AppException):
    status_code = 503
    code = "PRODUCT_SEARCH_UNAVAILABLE"


SOURCE_FIELDS = [
    "product_id", "category_id", "brand_name", "product_name", "flags",
    "list_price", "sale_price", "rating_pct", "image_url",
    "product_category_links", "review_total", "wishlist_count", "source_review_count",
]
SORTS = {
    "rank": [{"display_rank": "asc"}, {"product_id": "asc"}],
    "source_reviews": [{"source_review_count": "desc"}, {"product_id": "asc"}],
    "low": [{"sale_price": {"order": "asc", "missing": "_first"}}, {"product_id": "asc"}],
    "high": [{"sale_price": {"order": "desc", "missing": "_last"}}, {"product_id": "asc"}],
    "sale": [{"discount_pct": "desc"}, {"product_id": "asc"}],
    "new": [{"product_id": "desc"}],
    "id": [{"product_id": "asc"}],
}

def name_priority_sort(query):
    return {"_script": {
        "type": "number",
        "order": "asc",
        "script": {
            "lang": "painless",
            "source": """
                String name = doc['search_name'].value;
                String brand = doc['brand_name'].value.replace(" ", "");
                name = name.substring(brand.length());
                for (String term : params.terms) {
                    if (!name.contains(term)) return 1;
                }
                return 0;
            """,
            "params": {"terms": split_keywords(query)},
        },
    }}


def query_body(query, include_categories, pagination, sort, category_id, brand):
    if pagination.offset + pagination.page_size > 10000:
        raise InvalidRequestException("Search supports the first 10,000 results. Narrow the filters.",
                                      code="SEARCH_PAGE_LIMIT")
    body = search_query(query, include_categories)
    body.update({"from": pagination.offset, "size": pagination.page_size,
                 "track_total_hits": True, "timeout": "5s", "_source": SOURCE_FIELDS,
                 "sort": SORTS[sort]})
    if sort in ("rank", "source_reviews"):
        body["sort"] = [name_priority_sort(query), *SORTS[sort]]
    filters = body.get("query", {}).get("bool", {}).get("filter")
    if filters is not None:
        if category_id is not None:
            filters.append({"term": {"category_ids": category_id}})
        if brand is not None:
            filters.append({"term": {"brand_name": brand.lower()}})
    return body


def fuzzy_query_body(query, include_categories, pagination, sort, category_id, brand):
    fuzzy = fuzzy_search_query(query, include_categories)
    if fuzzy is None:
        return None
    body = query_body(query, include_categories, pagination, sort, category_id, brand)
    filters = []
    if category_id is not None:
        filters.append({"term": {"category_ids": category_id}})
    if brand is not None:
        filters.append({"term": {"brand_name": brand.lower()}})
    fuzzy["bool"]["filter"] = filters
    body["query"] = fuzzy
    if sort in ("rank", "source_reviews"):
        body["sort"] = [{"_score": "desc"}, *SORTS[sort]]
    return body


def product_item(source):
    # Required fields intentionally fail closed when the configured index has the wrong schema.
    stats_fields = ("review_total", "wishlist_count")
    has_indexed_stats = any(key in source for key in stats_fields)
    integer_fields = ("product_id", "category_id", "list_price", "sale_price", "source_review_count")
    if has_indexed_stats:
        integer_fields += stats_fields
    if any(type(source[k]) is not int or source[k] < 0 for k in integer_fields):
        raise ValueError("Invalid product number")
    if source["product_id"] == 0 or not all(isinstance(source[k], str) for k in ("brand_name", "product_name")):
        raise ValueError("Invalid product identity")
    links = source["product_category_links"]
    if not isinstance(links, list):
        raise ValueError("Invalid links")
    converted = []
    for link in links:
        if type(link["category_id"]) is not int or (link["display_rank"] is not None and type(link["display_rank"]) is not int):
            raise ValueError("Invalid link")
        converted.append({"category": link["category_id"], "position": link["display_rank"]})
    converted.sort(key=lambda link: (link["position"] is not None, link["position"] or 0))
    rating = source.get("rating_pct")
    return {"id": source["product_id"], "category": source["category_id"],
            "brand": source["brand_name"], "name": source["product_name"],
            "list": source["list_price"], "price": source["sale_price"],
            "source_review_count": source["source_review_count"],
            "reviews": source.get("review_total"), "likes": source.get("wishlist_count"),
            "image": source.get("image_url"), "flags": source.get("flags"),
            "rating": int(Decimal(str(rating)).quantize(Decimal("1"), rounding=ROUND_HALF_UP)) if rating is not None else None,
            "links": converted}


def search_products(query, include_categories, pagination, sort, category_id, brand):
    body = query_body(query, include_categories, pagination, sort, category_id, brand)
    try:
        index = os.getenv("ELASTICSEARCH_PRODUCT_INDEX", "")
        if not re.fullmatch(r"[a-z0-9][a-z0-9_.-]{0,254}", index):
            raise ValueError("Invalid product index")
        send = es_request()
        path = f"/{index}/_search?allow_partial_search_results=false"
        response = send("POST", path, body)
        if response.get("timed_out") is not False or response["_shards"]["failed"] != 0:
            raise ValueError("Partial search response")
        total = response["hits"]["total"]
        if total["relation"] != "eq" or type(total["value"]) is not int or total["value"] < 0:
            raise ValueError("Inexact total")
        if total["value"] == 0:
            fallback = fuzzy_query_body(query, include_categories, pagination, sort, category_id, brand)
            if fallback is not None:
                response = send("POST", path, fallback)
                if response.get("timed_out") is not False or response["_shards"]["failed"] != 0:
                    raise ValueError("Partial search response")
                total = response["hits"]["total"]
                if total["relation"] != "eq" or type(total["value"]) is not int or total["value"] < 0:
                    raise ValueError("Inexact total")
        hits = response["hits"]["hits"]
        if len(hits) > pagination.page_size:
            raise ValueError("Oversized page")
        items = [product_item(hit["_source"]) for hit in hits]
        if len({item["id"] for item in items}) != len(items):
            raise ValueError("Duplicate products")
        return items, total["value"]
    except (ValueError, KeyError, TypeError, OSError, ArithmeticError):
        # Do not return upstream response bodies, URLs, credentials or certificate paths.
        raise SearchUnavailable("Product search is temporarily unavailable.") from None
