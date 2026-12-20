from abc import ABC, abstractmethod

from src.domain.models.stock import Product, StockMovement
from src.shared.pagination import Page


class StockPort(ABC):
    """Productos (SKU y stock) y el ledger de movimientos, guardados por nosotros.

    Errores:
        NotFoundError: `get_product` o `record_movements` con un SKU que no existe.
        ConflictError: `record_movements` con un stock que cambió desde que se leyó.
    """

    @abstractmethod
    async def create_products(self, products: list[Product]) -> None:
        """Guarda los productos."""

    @abstractmethod
    async def find_products(self, skus: list[str]) -> dict[str, Product]:
        """Los productos que existen, por SKU. Los SKUs inexistentes no aparecen."""

    @abstractmethod
    async def list_products(self, page: int, page_size: int) -> Page[Product]:
        """Productos por stock ascendente y después por SKU: los que no tienen stock, primero.

        Una `page` fuera de rango se ajusta a la última.
        """

    @abstractmethod
    async def get_product(self, sku: str) -> Product:
        """El producto del SKU. Lanza `NotFoundError` si no existe."""

    @abstractmethod
    async def find_movements(self, order_id: int) -> list[StockMovement]:
        """Los movimientos de la orden."""

    @abstractmethod
    async def record_movements(
        self, movements: list[StockMovement], expected_stock: dict[str, int]
    ) -> list[Product]:
        """Inserta los movimientos y aplica cada delta al stock, todo en una transacción.

        Cada SKU se actualiza solo si su stock sigue siendo el de `expected_stock`
        (control de concurrencia). Lanza `ConflictError`, sin escribir nada, si alguno cambió.
        Devuelve los productos actualizados.
        """
