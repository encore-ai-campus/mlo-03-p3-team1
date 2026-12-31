from typing import Annotated, Literal

from fastapi import Path
from pydantic import BaseModel, ConfigDict, Field

StoreCode = Annotated[str, Path(pattern=r"^ST-[A-Za-z0-9-]+$", max_length=32)]


class StoreVisitorCount(BaseModel):
    model_config = ConfigDict(extra="forbid")

    visitor_count: Annotated[int, Field(strict=True, ge=0, le=20)]


class StoreSceneSettings(StoreVisitorCount):
    size: Literal["small", "medium", "large"]


class StoreScene(StoreSceneSettings):
    running: bool


class StoreSceneItem(StoreScene):
    warehouse_id: str
    name: str


class StoreSimulationStatus(BaseModel):
    model_config = ConfigDict(extra="forbid")

    running: Annotated[bool, Field(strict=True)]


class StoreSimulationStatusResult(StoreSimulationStatus):
    store_count: int


class StoreVisitorCountResult(StoreVisitorCount):
    store_count: int
