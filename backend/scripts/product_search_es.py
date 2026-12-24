from services.search.product_search import MIN_GRAM, MAX_GRAM, search_query
from services.search.elasticsearch import es_request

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
