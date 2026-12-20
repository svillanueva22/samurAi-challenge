from abc import ABC, abstractmethod

from src.domain.models.publications import Publication
from src.shared.pagination import Page


class PublicationsPort(ABC):
    """Publicaciones y variaciones guardadas por nosotros."""

    @abstractmethod
    async def create_publications(self, publications: list[Publication]) -> None:
        """Guarda las publicaciones con sus variaciones.

        Lanza `NotFoundError`, sin guardar nada, si alguna variación tiene un SKU que no existe.
        """

    @abstractmethod
    async def find_by_sku(self, sku: str) -> list[Publication]:
        """Las publicaciones con alguna variación de ese SKU, con todas sus variaciones."""

    @abstractmethod
    async def find_by_skus(self, skus: list[str]) -> list[Publication]:
        """Las publicaciones con alguna variación de esos SKUs, por `id`, con todas sus variaciones.

        Cada publicación aparece una sola vez aunque venda varios de esos SKUs.
        """

    @abstractmethod
    async def update_statuses(self, publications: list[Publication]) -> None:
        """Actualiza el status y el `paused_reason` de cada publicación y de sus variaciones."""

    @abstractmethod
    async def list_publications(self, page: int, page_size: int) -> Page[Publication]:
        """Publicaciones por `id`. Una `page` fuera de rango se ajusta a la última."""
