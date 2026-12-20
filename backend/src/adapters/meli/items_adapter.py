import httpx
from pydantic import ValidationError

from src.adapters.meli.http import get_json
from src.adapters.meli.schemas import MeliItem
from src.domain.models.items import Item
from src.domain.ports.marketplace_items_port import MarketplaceItemsPort
from src.shared.exceptions import InvalidExternalResponseError


class MeliItemsAdapter(MarketplaceItemsPort):
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def get_item(self, item_id: str) -> Item:
        payload = await get_json(self._http, f"/items/{item_id}")
        try:
            return MeliItem.model_validate(payload).to_domain()
        except ValidationError as exc:
            raise InvalidExternalResponseError(
                f"La publicación {item_id} de Meli no tiene el formato esperado: {exc}"
            ) from exc
