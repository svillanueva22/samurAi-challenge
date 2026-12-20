from abc import ABC, abstractmethod

from src.domain.models.stock import StockSnapshot


class WarehouseStockPort(ABC):
    """El conteo de stock del depósito del vendedor.

    Errores:
        InvalidExternalResponseError: la fuente no existe o tiene un formato inválido.
    """

    @abstractmethod
    async def get_snapshot(self) -> StockSnapshot:
        """El conteo completo: stock por SKU y el momento en que se contó."""
