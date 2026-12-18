from pydantic import BaseModel


class SearchResults(BaseModel):
    product_ids: list[int]
