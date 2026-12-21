from pydantic import BaseModel, Field


class Pagination(BaseModel):
    page: int = Field(default=1, ge=1, le=10000)
    page_size: int = Field(default=40, ge=1, le=100)

    @property
    def offset(self):
        return (self.page - 1) * self.page_size

    def result(self, items, total):
        return {"items": items, "total": total, "page": self.page, "page_size": self.page_size}
