from typing import Annotated, Literal

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field, model_validator

StoreCode = Annotated[str, Path(pattern=r"^ST-[A-Za-z0-9-]+$", max_length=32)]
VisitorCount = Annotated[int, Field(strict=True, ge=0, le=20)]
StoreSize = Literal["small", "medium", "large"]


class StoreVisitorCount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visitor_count: VisitorCount


class StoreSceneSettings(StoreVisitorCount):
    size: StoreSize


class StoreScene(StoreSceneSettings):
    running: bool


class StoreSceneItem(StoreScene):
    warehouse_id: str
    name: str
    address: str | None


class StoreVisitorRange(BaseModel):
    model_config = ConfigDict(extra="forbid")

    minimum: VisitorCount
    maximum: VisitorCount

    @model_validator(mode="after")
    def check_range(self):
        if self.minimum > self.maximum:
            raise ValueError("최솟값은 최댓값 이하여야 합니다.")
        return self


class StoreVisitorRanges(BaseModel):
    model_config = ConfigDict(extra="forbid")

    small: StoreVisitorRange
    medium: StoreVisitorRange
    large: StoreVisitorRange


class StoreVisitorAssignment(StoreVisitorCount):
    warehouse_id: str


class StoreRandomVisitorResult(BaseModel):
    assignments: list[StoreVisitorAssignment]


class StoreSimulationStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    running: Annotated[bool, Field(strict=True)]


class StoreSimulationStatusResult(StoreSimulationStatus):
    store_count: int


class StoreVisitorCountResult(StoreVisitorCount):
    store_count: int
