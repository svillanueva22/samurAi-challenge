from collections.abc import Callable

from src.domain.models.publications import (
    Listing,
    PauseReason,
    Publication,
    PublicationStatus,
    Variation,
    VariationStatus,
)
from src.domain.ports.marketplace_publications_port import MarketplacePublicationsPort
from src.domain.ports.publications_port import PublicationsPort
from src.shared.pagination import Page


class PublicationsService:
    """Publicaciones del vendedor: el catálogo, y las pausas y reactivaciones por falta de stock."""

    def __init__(
        self,
        publications: PublicationsPort,
        marketplace_publications: MarketplacePublicationsPort,
    ) -> None:
        self._publications = publications
        self._marketplace_publications = marketplace_publications

    async def fetch_catalog(self) -> list[Publication]:
        """El catálogo completo del vendedor en el marketplace."""
        return await self._marketplace_publications.list_publications()

    async def save_catalog(
        self, publications: list[Publication], out_of_stock_skus: set[str]
    ) -> list[Publication]:
        """Guarda el catálogo con los SKUs sin stock ya pausados. Devuelve lo que guardó."""
        to_save = [_pause_skus(publication, out_of_stock_skus) for publication in publications]
        await self._publications.create_publications(to_save)
        return to_save

    async def pause_sku(self, sku: str) -> list[Publication]:
        """Pausa por falta de stock las variaciones del SKU y las publicaciones que quedan sin
        ninguna variación activa. Devuelve solo las publicaciones que cambiaron."""
        return await self._update_where_changed(sku, lambda p: _pause_skus(p, {sku}))

    async def reactivate_sku(self, sku: str) -> list[Publication]:
        """Reactiva lo que se había pausado por falta de stock para el SKU."""
        return await self._update_where_changed(sku, lambda p: _reactivate_sku(p, sku))

    async def list_by_sku(self, sku: str) -> list[Publication]:
        return await self._publications.find_by_sku(sku)

    async def find_listings(self, skus: list[str]) -> dict[str, list[Listing]]:
        """Dónde se vende cada SKU: una entrada por variación de ese SKU, por publicación y
        variación. Todo SKU pedido aparece, con `[]` si no se vende en ninguna publicación."""
        listings: dict[str, list[Listing]] = {sku: [] for sku in skus}
        for publication in await self._publications.find_by_skus(skus):
            for variation in publication.variations:
                if variation.sku in listings:
                    listings[variation.sku].append(_listing(publication, variation))
        return listings

    async def list_publications(self, page: int, page_size: int) -> Page[Publication]:
        return await self._publications.list_publications(page, page_size)

    async def _update_where_changed(
        self, sku: str, rule: Callable[[Publication], Publication]
    ) -> list[Publication]:
        current = await self._publications.find_by_sku(sku)
        changed = [
            updated for publication in current if (updated := rule(publication)) != publication
        ]
        if changed:
            await self._publications.update_statuses(changed)
        return changed


# --- Rules: pure functions over the frozen models -------------------------------------------


def _pause_skus(publication: Publication, skus: set[str]) -> Publication:
    """Pauses the active variations of those SKUs."""
    variations = [
        _paused(variation)
        if variation.sku in skus and variation.status == VariationStatus.ACTIVE
        else variation
        for variation in publication.variations
    ]
    if variations == publication.variations:
        return publication

    update: dict = {"variations": variations}
    if publication.status == PublicationStatus.ACTIVE and not _has_active(variations):
        update |= {"status": PublicationStatus.PAUSED, "paused_reason": PauseReason.OUT_OF_STOCK}
    return publication.model_copy(update=update)


def _reactivate_sku(publication: Publication, sku: str) -> Publication:
    """Reactivates the SKU's variations paused for being out of stock."""
    variations = [
        _activated(variation)
        if variation.sku == sku
        and variation.status == VariationStatus.PAUSED
        and variation.paused_reason == PauseReason.OUT_OF_STOCK
        else variation
        for variation in publication.variations
    ]
    update: dict = {"variations": variations}
    if (
        publication.status == PublicationStatus.PAUSED
        and publication.paused_reason == PauseReason.OUT_OF_STOCK
        and _has_active(variations)
    ):
        update |= {"status": PublicationStatus.ACTIVE, "paused_reason": None}
    return publication.model_copy(update=update)


def _listing(publication: Publication, variation: Variation) -> Listing:
    """A variation sells only if its publication is active: otherwise the publication's status
    is the one that matters."""
    status = (
        PublicationStatus(variation.status.value)
        if publication.status == PublicationStatus.ACTIVE
        else publication.status
    )
    return Listing(
        publication_id=publication.id,
        variation_id=variation.marketplace_variation_id,
        title=publication.title,
        variation_label=variation.label,
        status=status,
    )


def _paused(variation: Variation) -> Variation:
    return variation.model_copy(
        update={"status": VariationStatus.PAUSED, "paused_reason": PauseReason.OUT_OF_STOCK}
    )


def _activated(variation: Variation) -> Variation:
    return variation.model_copy(update={"status": VariationStatus.ACTIVE, "paused_reason": None})


def _has_active(variations: list[Variation]) -> bool:
    return any(variation.status == VariationStatus.ACTIVE for variation in variations)
