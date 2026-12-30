"""Client-reported shopping actions. Business/LOT facts remain in their own ledgers."""
from datetime import datetime, timedelta, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field, model_validator

PositiveId = Annotated[int, Field(strict=True, gt=0, le=9007199254740991)]
BANNER_NAMES = {
    "moisture_care": ("깊은 수분감",),
    "lip_makeup": ("맑은 립 컬러",),
    "holiday_gifts": ("설날", "명절 선물 고르기"),  # Keep accepting events from previously deployed Shop bundles.
    "heatwave_care": ("폭염 대비 뷰티",),
    "sns_beauty": ("SNS 뷰티 아이템",),
}


class PurchasedItem(BaseModel):
    model_config = ConfigDict(extra="forbid")
    product_id: PositiveId
    quantity: int = Field(strict=True, ge=1, le=20)


class BehaviorEvent(BaseModel):
    model_config = ConfigDict(extra="forbid")
    schema_version: Literal[1] = 1
    event_id: UUID
    event_time: AwareDatetime
    anonymous_id: UUID
    session_id: UUID
    event_type: Literal["BANNER_CLICKED", "CATEGORY_VIEWED", "SEARCH_PERFORMED", "PRODUCT_VIEWED",
                        "CART_ITEM_ADDED", "ORDER_COMPLETED"]
    entry_source: Literal["banner", "search", "category", "home", "product_detail", "cart", "direct"]
    region_id: Literal[1, 2, 3, 4, 5, 6] | None = None
    region_source: Literal["unknown", "confirmed_store", "delivery_address", "generated"] = "unknown"
    region_is_generated: bool = Field(default=False, strict=True)
    banner_id: Literal["moisture_care", "lip_makeup", "holiday_gifts", "heatwave_care", "sns_beauty"] | None = None
    banner_name: str | None = Field(default=None, max_length=50)
    data_source: Literal["shop", "simulation"] = "shop"
    simulation_run_id: UUID | None = None
    product_id: PositiveId | None = None
    category_id: PositiveId | None = None
    quantity: int | None = Field(default=None, strict=True, ge=1, le=20)
    cart_scope: Literal["guest", "member"] | None = None
    search_request_id: UUID | None = None
    query_length: int | None = Field(default=None, strict=True, ge=1, le=150)
    result_count: int | None = Field(default=None, strict=True, ge=0)
    page: int | None = Field(default=None, strict=True, ge=1, le=10000)
    search_action: Literal["initial", "load_more", "retry"] | None = None
    order_id: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]{1,64}$")
    items: list[PurchasedItem] | None = Field(default=None, min_length=1, max_length=100)

    @model_validator(mode="after")
    def validate_action(self):
        now = datetime.now(timezone.utc)
        if not now - timedelta(days=1) <= self.event_time <= now + timedelta(minutes=10):
            raise ValueError("event_time outside collection window")
        if (self.data_source == "simulation") != (self.simulation_run_id is not None):
            raise ValueError("simulation run must be identified")
        if (self.region_source == "unknown") != (self.region_id is None):
            raise ValueError("region needs a known source, no default region")
        if self.region_is_generated != (self.region_source == "generated"):
            raise ValueError("generated region must be marked")
        if self.region_is_generated and self.data_source != "simulation":
            raise ValueError("generated regions belong only to simulation")
        required = {
            "BANNER_CLICKED": set(),
            "CATEGORY_VIEWED": {"category_id", "result_count"},
            "SEARCH_PERFORMED": {"search_request_id", "query_length", "result_count", "page", "search_action"},
            "PRODUCT_VIEWED": {"product_id"},
            "CART_ITEM_ADDED": {"product_id", "quantity", "cart_scope"},
            "ORDER_COMPLETED": {"order_id", "items"},
        }
        action_fields = {"product_id", "category_id", "quantity", "cart_scope", "search_request_id", "query_length",
                         "result_count", "page", "search_action", "order_id", "items"}
        present = {name for name in action_fields if getattr(self, name) is not None}
        expected = required[self.event_type]
        if self.event_type == "SEARCH_PERFORMED" and self.category_id is not None:
            expected = expected | {"category_id"}
        if present != expected:
            raise ValueError("invalid action fields")
        if self.banner_name not in BANNER_NAMES.get(self.banner_id, (None,)):
            raise ValueError("banner id and name must match")
        if self.event_type == "BANNER_CLICKED" and (not self.banner_id or self.entry_source != "banner"):
            raise ValueError("banner click needs banner identity")
        self.event_time = self.event_time.astimezone(timezone.utc)
        return self


class BehaviorBatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    events: list[BehaviorEvent] = Field(min_length=1, max_length=20)
