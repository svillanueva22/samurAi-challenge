from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ItemStatus(StrEnum):
    """Estados de una publicación en el marketplace."""

    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"
    UNDER_REVIEW = "under_review"
    INACTIVE = "inactive"


class ItemVariation(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    sku: str | None
    available_quantity: int = Field(ge=0)


class Item(BaseModel):
    """Una publicación del vendedor en el marketplace."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    status: ItemStatus
    sku: str | None  # may be missing
    available_quantity: int = Field(ge=0)
    variations: list[ItemVariation]
