from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class PublicationStatus(StrEnum):
    """Estados de una publicación en el marketplace."""

    ACTIVE = "active"
    PAUSED = "paused"
    CLOSED = "closed"
    UNDER_REVIEW = "under_review"
    INACTIVE = "inactive"


class VariationStatus(StrEnum):
    """Estados de una variación."""

    ACTIVE = "active"
    PAUSED = "paused"


class PauseReason(StrEnum):
    """Motivo por el que pausamos nosotros una publicación o variación.

    Solo reactivamos lo que pausamos con un motivo propio.
    """

    OUT_OF_STOCK = "out_of_stock"


class Variation(BaseModel):
    """Una variación de una publicación.

    Un ítem sin variaciones se modela con una variación sintética (`marketplace_variation_id=None`).
    """

    model_config = ConfigDict(frozen=True)

    marketplace_variation_id: int | None  # None = synthetic variation of an item without variations
    sku: str | None  # None = not tracked in stock
    status: VariationStatus
    paused_reason: PauseReason | None


class Publication(BaseModel):
    """Una publicación del vendedor en el marketplace."""

    model_config = ConfigDict(frozen=True)

    id: str
    title: str
    status: PublicationStatus
    paused_reason: PauseReason | None
    variations: list[Variation] = Field(min_length=1)
