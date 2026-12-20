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


class OrderItem(BaseModel):
    """Una línea de la orden: qué publicación (y variación) se vendió y cuántas unidades."""

    model_config = ConfigDict(frozen=True)

    item_id: str
    variation_id: int | None
    sku: str | None  # puede faltar
    title: str
    quantity: int = Field(gt=0)
    unit_price: Decimal = Field(ge=0)


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    status: OrderStatus
    date_created: AwareDatetime
    date_closed: AwareDatetime | None  # fecha de pago; None si no está paga
    last_updated: AwareDatetime  # versión de la orden: decide si un upsert pisa la guardada
    total_amount: Decimal = Field(ge=0)
    currency_id: str
    shipping_id: int | None
    logistic_type: LogisticType | None  # None si la orden no tiene envío
    items: list[OrderItem]


class OrderFilters(BaseModel):
    model_config = ConfigDict(frozen=True)

    status: OrderStatus | None = None
    logistic_type: LogisticType | None = None


class UpsertResult(StrEnum):
    CREATED = "created"
    UPDATED = "updated"
    SKIPPED = "skipped"  # el last_updated que llegó es igual o anterior al guardado
