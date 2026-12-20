from enum import StrEnum
from typing import Annotated

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.domain.models.alerts import Alert
from src.domain.models.orders import OrderStockStatus
from src.domain.models.publications import Listing, Publication


class Product(BaseModel):
    """Un SKU y su stock en el depósito del vendedor."""

    model_config = ConfigDict(frozen=True)

    sku: str
    stock: int = Field(ge=0)
    counted_at: AwareDatetime  # as_of of the warehouse count


class MovementKind(StrEnum):
    SALE = "sale"
    RETURN = "return"


class StockMovement(BaseModel):
    """Un movimiento del ledger de stock de una orden."""

    model_config = ConfigDict(frozen=True)

    order_id: int
    sku: str
    kind: MovementKind
    quantity: int = Field(gt=0)  # the sign comes from `kind`
    created_at: AwareDatetime


class StockSnapshot(BaseModel):
    """El conteo del depósito, tal como lo informa `WarehouseStockPort`."""

    model_config = ConfigDict(frozen=True)

    seller_id: int
    as_of: AwareDatetime
    quantities: dict[str, Annotated[int, Field(ge=0)]]  # sku -> stock


class StockOutcome(BaseModel):
    """Resultado de aplicar una orden al stock."""

    model_config = ConfigDict(frozen=True)

    stock_status: OrderStockStatus
    movements: list[StockMovement]  # the ones recorded by this call
    paused_skus: list[str]
    reactivated_skus: list[str]
    alert: Alert | None  # the alert created or resolved


class InitialStockLoad(BaseModel):
    """Resultado de la carga inicial del stock y del catálogo."""

    model_config = ConfigDict(frozen=True)

    products: list[Product]  # by SKU
    out_of_stock_skus: list[str]  # products with stock 0, sorted
    publications: list[Publication]  # the catalog as saved, with the out-of-stock pauses applied


class SkuStock(BaseModel):
    """El stock de un SKU y las publicaciones que lo venden, con todas sus variaciones."""

    model_config = ConfigDict(frozen=True)

    sku: str
    stock: int = Field(ge=0)
    counted_at: AwareDatetime
    publications: list[Publication]


class StockEntry(BaseModel):
    """El stock de un SKU y dónde se vende, una entrada por publicación o variación."""

    model_config = ConfigDict(frozen=True)

    sku: str
    stock: int = Field(ge=0)
    counted_at: AwareDatetime
    listings: list[Listing]
