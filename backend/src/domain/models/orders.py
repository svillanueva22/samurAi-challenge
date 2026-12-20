from datetime import date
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
    last_updated: (
        AwareDatetime  # order version: decides whether an upsert overwrites the stored one
    )
    total_amount: Decimal = Field(ge=0)
    currency_id: str
    shipping_id: int | None
    logistic_type: LogisticType | None  # None if the order has no shipment
    items: list[OrderItem]
    # Internal; warehouse stock, independent of the marketplace's stock_status.
    stock_status: OrderStockStatus = OrderStockStatus.NONE
    # Internal. Argentine calendar day the order must be dispatched by;
    # None if it never entered the queue.
    required_dispatch_date: date | None = None
    dispatched_at: AwareDatetime | None = None  # ours; the seller marked it as dispatched
    dispatch_removed_at: AwareDatetime | None = None  # ours; the seller took it out of the queue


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
    # The dispatch date this version qualifies for; None if it doesn't enter the queue or SKIPPED.
    # The stored date is never recalculated, so it may differ from this one.
    required_dispatch_date: date | None
