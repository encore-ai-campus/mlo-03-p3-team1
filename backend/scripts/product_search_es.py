import json
import os
import ssl
from base64 import b64encode
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urlsplit

from app.common.search import split_keywords

MIN_GRAM = 2
MAX_GRAM = 12


def index_mapping():
    search_field = {
        "type": "keyword",
        "fields": {"grams": {"type": "text", "analyzer": "product_substring"}},
    }
    stored_string = {"type": "keyword", "index": False, "doc_values": False}
    return {
        "settings": {
            "number_of_shards": 1,
            "number_of_replicas": 0,
            "index.max_ngram_diff": MAX_GRAM - MIN_GRAM,
            "analysis": {
                "filter": {"product_grams": {"type": "ngram", "min_gram": MIN_GRAM, "max_gram": MAX_GRAM}},
                "analyzer": {"product_substring": {"tokenizer": "keyword", "filter": ["product_grams"]}},
            },
        },
        "mappings": {
            "dynamic": "strict",
            "properties": {
                "product_id": {"type": "unsigned_long"},
                "category_id": {"type": "long"},
                "brand_name": {"type": "keyword", "normalizer": "lowercase"},
                "product_name": stored_string,
                "flags": stored_string,
                "image_url": stored_string,
                "list_price": {"type": "long"},
                "sale_price": {"type": "long"},
                "discount_pct": {"type": "integer"},
                "rating_pct": {"type": "scaled_float", "scaling_factor": 100},
                "review_count": {"type": "long"},
                "review_total": {"type": "long"},
                "wishlist_count": {"type": "long"},
                "display_rank": {"type": "long"},
                "category_ids": {"type": "long"},
                "product_category_links": {"type": "object", "enabled": False},
                "search_name": search_field,
                "search_all": search_field,
            },
        },
    }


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


def es_request():
    environment = ("ELASTICSEARCH_URL", "ELASTICSEARCH_USERNAME", "ELASTICSEARCH_PASSWORD")
    missing = [name for name in environment if not os.getenv(name)]
    if missing:
        raise ValueError("Missing settings: " + ", ".join(missing))
    url, username, password = (os.environ[name] for name in environment)
    endpoint = urlsplit(url)
    if (endpoint.scheme != "https" or not endpoint.hostname or endpoint.username is not None
            or endpoint.query or endpoint.fragment):
        raise ValueError("ELASTICSEARCH_URL must be an HTTPS URL without credentials, query, or fragment")
    context = ssl.create_default_context(cafile=os.getenv("ELASTICSEARCH_CA_CERT") or None)
    authorization = b64encode(f"{username}:{password}".encode()).decode()
    def send(method, path, body=None):
        if isinstance(body, bytes):
            data, content_type = body, "application/x-ndjson"
        else:
            data = json.dumps(body).encode() if body is not None else None
            content_type = "application/json"
        headers = {"Authorization": f"Basic {authorization}", "Content-Type": content_type}
        connection = HTTPSConnection(endpoint.hostname, endpoint.port, context=context, timeout=10)
        try:
            connection.request(method, endpoint.path.rstrip("/") + path, body=data, headers=headers)
            with connection.getresponse() as response:
                if not 200 <= response.status < 300:
                    raise ValueError(f"Elasticsearch {method} {path}: HTTP {response.status}")
                return json.load(response)
        except (OSError, HTTPException) as error:
            raise ValueError(f"Elasticsearch {method} {path}: {type(error).__name__}") from None
        finally:
            connection.close()

    return send
