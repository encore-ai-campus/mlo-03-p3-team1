from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class ProductCreate(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    source_goods_no: str = Field(min_length=1, max_length=30)
    brand_name: str = Field(min_length=1, max_length=100)
    product_name: str = Field(min_length=1, max_length=300)
    category_id: int = Field(strict=True, gt=0, le=2**32 - 1)
    list_price: int = Field(strict=True, gt=0, le=2**32 - 1)
    sale_price: int = Field(strict=True, gt=0, le=2**32 - 1)
    image_url: HttpUrl | None = Field(default=None, max_length=500)
    flags: str | None = Field(default=None, max_length=200)
    warehouse_id: str = Field(min_length=1, max_length=32)
    quantity: int = Field(strict=True, ge=0, le=1_000_000)

    @model_validator(mode="after")
    def validate_price(self):
        if self.sale_price > self.list_price:
            raise ValueError("판매가는 정상가 이하여야 합니다.")
        return self


class Category(BaseModel):
    category_id: int
    name: str
    parent_name: str


class Center(BaseModel):
    warehouse_id: str
    name: str


class ProductOptions(BaseModel):
    categories: list[Category]
    centers: list[Center]


class ProductResult(BaseModel):
    product_id: int
    published: bool
