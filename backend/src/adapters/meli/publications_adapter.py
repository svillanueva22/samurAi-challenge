import httpx
from pydantic import ValidationError

from src.adapters.meli.http import get_json
from src.adapters.meli.schemas import MeliItem
from src.domain.models.publications import Publication
from src.domain.ports.marketplace_publications_port import MarketplacePublicationsPort
from src.shared.exceptions import InvalidExternalResponseError


class MeliPublicationsAdapter(MarketplacePublicationsPort):
    def __init__(self, http: httpx.AsyncClient) -> None:
        self._http = http

    async def get_publication(self, publication_id: str) -> Publication:
        payload = await get_json(self._http, f"/items/{publication_id}")
        try:
            return MeliItem.model_validate(payload).to_domain()
        except ValidationError as exc:
            raise InvalidExternalResponseError(
                f"La publicación {publication_id} de Meli no tiene el formato esperado: {exc}"
            ) from exc

    async def list_publications(self) -> list[Publication]:
        payload = await get_json(self._http, "/items")
        if not isinstance(payload, list):
            raise InvalidExternalResponseError(
                "El catálogo de Meli no es una lista de publicaciones"
            )
        try:
            return [MeliItem.model_validate(item).to_domain() for item in payload]
        except ValidationError as exc:
            raise InvalidExternalResponseError(
                f"El catálogo de Meli tiene una publicación sin el formato esperado: {exc}"
            ) from exc
