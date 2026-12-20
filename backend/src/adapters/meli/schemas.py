"""Payloads crudos de la API de Meli y su traducción a los modelos de dominio.

Solo se declaran los campos que usa el dominio; el resto se ignora.
"""

from decimal import Decimal

from pydantic import AwareDatetime, BaseModel

from src.domain.models.orders import Order, OrderItem
from src.domain.models.publications import Publication, Variation, VariationStatus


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
    shipping_details: MeliShippingDetails | None = (
        None  # in the real API it's fetched with GET /shipments/{id}
    )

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


class MeliAttributeCombination(BaseModel):
    value_name: str | None = None


class MeliItemVariation(BaseModel):
    id: int
    seller_custom_field: str | None = None  # variation SKU
    attribute_combinations: list[MeliAttributeCombination] = []

    def label(self) -> str | None:
        """Los valores de la combinación, por ejemplo "Negro / M". None si no hay ninguno."""
        values = [a.value_name for a in self.attribute_combinations if a.value_name]
        return " / ".join(values) or None


class MeliItem(BaseModel):
    id: str
    title: str
    status: str
    seller_custom_field: str | None = None  # item SKU; ignored when the item has variations
    variations: list[MeliItemVariation] = []

    def to_domain(self) -> Publication:
        if self.variations:
            variations = [
                Variation(
                    marketplace_variation_id=variation.id,
                    sku=variation.seller_custom_field,
                    label=variation.label(),
                    status=VariationStatus.ACTIVE,
                    paused_reason=None,
                )
                for variation in self.variations
            ]
        else:
            # An item without variations gets one synthetic variation carrying the item SKU.
            variations = [
                Variation(
                    marketplace_variation_id=None,
                    sku=self.seller_custom_field,
                    label=None,
                    status=VariationStatus.ACTIVE,
                    paused_reason=None,
                )
            ]
        return Publication(
            id=self.id,
            title=self.title,
            status=self.status,
            paused_reason=None,
            variations=variations,
        )
