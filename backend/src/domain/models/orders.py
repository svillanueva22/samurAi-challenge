from decimal import Decimal
from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class OrderStatus(StrEnum):
    """Estados de una orden en el marketplace."""

    CONFIRMED = "confirmed"
    PAYMENT_REQUIRED = "payment_required"
    PAYMENT_IN_PROCESS = "payment_in_process"
    PARTIALLY_PAID = "partially_paid"
    PAID = "paid"
    PARTIALLY_REFUNDED = "partially_refunded"
    PENDING_CANCEL = "pending_cancel"
    CANCELLED = "cancelled"
    INVALID = "invalid"


class LogisticType(StrEnum):
    """Tipo logístico del envío."""

    FULFILLMENT = "fulfillment"
    SELF_SERVICE = "self_service"
    CROSS_DOCKING = "cross_docking"
    DROP_OFF = "drop_off"
    XD_DROP_OFF = "xd_drop_off"


class OrderStockStatus(StrEnum):
    """Efecto de una orden sobre nuestro stock. Es nuestro: el marketplace no lo informa."""

    NONE = "none"  # no effect: not paid, or cancelled without having deducted
    DEDUCTED = "deducted"
    RETURNED = "returned"
    INSUFFICIENT = "insufficient"
    FULFILLMENT = "fulfillment"
    UNTRACKED = "untracked"
    COUNTED_IN_SNAPSHOT = "counted_in_snapshot"


class OrderItem(BaseModel):
    """Una línea de la orden: qué publicación (y variación) se vendió y cuántas unidades."""

    model_config = ConfigDict(frozen=True)

    item_id: str
    variation_id: int | None
    sku: str | None  # may be missing
    title: str
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    status: OrderStatus
    date_created: AwareDatetime
    date_closed: AwareDatetime | None  # payment date; None if not paid
    last_updated: AwareDatetime  # order version: decides whether an upsert overwrites the stored one
    total_amount: Decimal = Field(ge=0)
    currency_id: str
    shipping_id: int | None
    logistic_type: LogisticType | None  # None if the order has no shipment
    items: list[OrderItem]
    stock_status: OrderStockStatus = OrderStockStatus.NONE  # ours; the marketplace does not provide it


class OrderFilters(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: OrderStatus | None = None
    logistic_type: LogisticType | None = None


class UpsertResult(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    SKIPPED = "skipped"  # the incoming last_updated is equal to or older than the stored one


class SyncResult(BaseModel):
    """Resultado de sincronizar una orden."""

    model_config = ConfigDict(frozen=True)

    upsert: UpsertResult
    stock_status: OrderStockStatus | None  # None if the upsert was SKIPPED (not evaluated)
