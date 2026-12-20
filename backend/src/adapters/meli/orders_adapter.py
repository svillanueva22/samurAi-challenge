import httpx
from pydantic import ValidationError

from src.adapters.meli.http import get_json
from src.adapters.meli.schemas import MeliOrder
from src.domain.models.orders import Order
from src.domain.ports.marketplace_orders_port import MarketplaceOrdersPort
from src.shared.exceptions import InvalidExternalResponseError


class MeliOrdersAdapter(MarketplaceOrdersPort):
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def get_order(self, order_id: int) -> Order:
        payload = await get_json(self._http, f"/orders/{order_id}")
        try:
            # ValidationError can come from the raw payload or from the domain
            # (e.g. an unknown status).
            return MeliOrder.model_validate(payload).to_domain()
        except ValidationError as exc:
            raise InvalidExternalResponseError(
                f"La orden {order_id} de Meli no tiene el formato esperado: {exc}"
            ) from exc
