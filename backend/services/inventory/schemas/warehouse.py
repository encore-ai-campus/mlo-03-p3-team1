from pydantic import BaseModel


class Location(BaseModel):
    id: str
    name: str
    type: str
    area: int
    address: str | None
    lon: float
    lat: float
    source: str
    status: str


class Warehouse(Location):
    stock: int
    capacity: int
    delayed: int


class Product(BaseModel):
    id: int
    name: str
    brand: str
    total: int


class Item(BaseModel):
    id: int
    name: str
    brand: str
    quantity: int


class Allocation(BaseModel):
    id: str
    quantity: int


class Distribution(Product):
    allocations: list[Allocation]
