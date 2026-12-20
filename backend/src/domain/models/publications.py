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
    label: str | None  # e.g. "Negro / M"; None in the synthetic variation or without attributes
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


class Listing(BaseModel):
    """Dónde se vende un SKU: una publicación, o una variación de una publicación."""

    model_config = ConfigDict(frozen=True)

    publication_id: str
    variation_id: int | None  # marketplace id; None for an item without variations
    title: str  # the publication's
    variation_label: str | None
    # Whether it's selling: the publication's status, or the variation's if the publication is
    # active.
    status: PublicationStatus
