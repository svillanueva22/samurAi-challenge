from pathlib import Path

from pydantic import TypeAdapter, ValidationError

from src.adapters.files.json_file import read_json
from src.adapters.meli.schemas import MeliItem
from src.domain.models.publications import Publication
from src.domain.ports.marketplace_publications_port import MarketplacePublicationsPort
from src.shared.exceptions import InvalidExternalResponseError, NotFoundError

_ITEMS_ADAPTER = TypeAdapter(list[MeliItem])


class MeliPublicationsFileAdapter(MarketplacePublicationsPort):
    """Lee una copia local del catálogo del marketplace (`items.json`).

    El archivo tiene el formato de Meli: un array JSON de ítems, igual que la respuesta de
    `GET /items`.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    async def get_publication(self, publication_id: str) -> Publication:
        for publication in await self.list_publications():
            if publication.id == publication_id:
                return publication
        raise NotFoundError(
            f"La publicación {publication_id} no está en el archivo {self._path.name}"
        )

    async def list_publications(self) -> list[Publication]:
        payload = await read_json(self._path)
        try:
            items = _ITEMS_ADAPTER.validate_python(payload)
        except ValidationError as exc:
            raise InvalidExternalResponseError(
                f"El archivo {self._path.name} no tiene el formato esperado: {exc}"
            ) from exc
        return [item.to_domain() for item in items]
