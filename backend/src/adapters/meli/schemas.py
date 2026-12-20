"""Payloads crudos de la API de Meli y su traducción a los modelos de dominio.

Solo se declaran los campos que usa el dominio; el resto se ignora.
"""

from decimal import Decimal

from pydantic import AwareDatetime, BaseModel

from src.domain.models.items import Item, ItemVariation
from src.domain.models.orders import Order, OrderItem


class MeliOrderItemDetail(BaseModel):
    id: str
    title: str
    variation_id: int | None = None
    seller_custom_field: str | None = None  # SKU


class MeliOrderItem(BaseModel):
    item: MeliOrderItemDetail
    quantity: int
    unit_price: Decimal


class MeliShipping(BaseModel):
    id: int | None = None


class MeliShippingDetails(BaseModel):
    logistic_type: str | None = None


class MeliOrder(BaseModel):
    id: int
    status: str
    date_created: AwareDatetime
    date_closed: AwareDatetime | None = None
    last_updated: AwareDatetime
    total_amount: Decimal
    currency_id: str
    order_items: list[MeliOrderItem]
    shipping: MeliShipping | None = None
    shipping_details: MeliShippingDetails | None = None  # en la API real se pide con GET /shipments/{id}

    def to_domain(self) -> Order:
        return Order(
            id=self.id,
            status=self.status,
            date_created=self.date_created,
            date_closed=self.date_closed,
            last_updated=self.last_updated,
            total_amount=self.total_amount,
            currency_id=self.currency_id,
            shipping_id=self.shipping.id if self.shipping else None,
            logistic_type=self.shipping_details.logistic_type if self.shipping_details else None,
            items=[
                OrderItem(
                    item_id=line.item.id,
                    variation_id=line.item.variation_id,
                    sku=line.item.seller_custom_field,
                    title=line.item.title,
                    quantity=line.quantity,
                    unit_price=line.unit_price,
                )
                for line in self.order_items
            ],
        )


class MeliItemVariation(BaseModel):
    id: int
    seller_custom_field: str | None = None  # SKU de la variación
    available_quantity: int


class MeliItem(BaseModel):
    id: str
    title: str
    status: str
    seller_custom_field: str | None = None  # SKU del ítem
    available_quantity: int
    variations: list[MeliItemVariation] = []

    def to_domain(self) -> Item:
        return Item(
            id=self.id,
            title=self.title,
            status=self.status,
            sku=self.seller_custom_field,
            available_quantity=self.available_quantity,
            variations=[
                ItemVariation(
                    id=variation.id,
                    sku=variation.seller_custom_field,
                    available_quantity=variation.available_quantity,
                )
                for variation in self.variations
            ],
        )
