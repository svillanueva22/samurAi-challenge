from abc import ABC, abstractmethod

from src.domain.models.orders import Order


class MarketplaceOrdersPort(ABC):
    """Órdenes tal como las tiene el marketplace donde vende el vendedor.

    Errores:
        NotFoundError: la orden no existe.
        ExternalAPIError: error transitorio (5xx, 429, timeout, red); se puede reintentar.
        InvalidExternalResponseError: error permanente (otro 4xx, payload inválido).
    """

    @abstractmethod
    async def get_order(self, order_id: int) -> Order: ...
