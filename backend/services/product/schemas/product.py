from pydantic import BaseModel, ConfigDict, Field, HttpUrl, model_validator


class ProductDisclosure(BaseModel):
    """상품정보제공고시 13개 항목. product_disclosures 컬럼과 이름을 맞춘다."""
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")

    volume_or_weight: str = Field(min_length=1, max_length=300)
    product_specification: str = Field(min_length=1, max_length=200)
    shelf_life: str = Field(min_length=1, max_length=200)
    directions: str = Field(min_length=1, max_length=10000)
    manufacturer: str = Field(min_length=1, max_length=200)
    responsible_seller: str = Field(min_length=1, max_length=200)
    customized_seller: str = Field(min_length=1, max_length=200)
    country_of_origin: str = Field(min_length=1, max_length=100)
    ingredients: str = Field(min_length=1, max_length=10000)
    functional_cosmetic_status: str = Field(min_length=1, max_length=200)
    precautions: str = Field(min_length=1, max_length=10000)
    quality_guarantee: str = Field(min_length=1, max_length=10000)
    customer_service_phone: str = Field(min_length=1, max_length=30)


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
    disclosure: ProductDisclosure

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
