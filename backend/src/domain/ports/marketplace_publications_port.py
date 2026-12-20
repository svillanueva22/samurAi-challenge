from abc import ABC, abstractmethod

from src.domain.models.publications import Publication


class MarketplacePublicationsPort(ABC):
    """Publicaciones del vendedor en el marketplace.

    Errores:
        NotFoundError: la publicación no existe.
        ExternalAPIError: error transitorio (5xx, 429, timeout, red); se puede reintentar.
        InvalidExternalResponseError: error permanente (otro 4xx, payload inválido).
    """

    @abstractmethod
    async def get_publication(self, publication_id: str) -> Publication: ...

    @abstractmethod
    async def list_publications(self) -> list[Publication]:
        """El catálogo completo del vendedor."""
