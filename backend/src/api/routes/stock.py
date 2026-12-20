from fastapi import APIRouter

from src.config.dependencies import StockServiceDep
from src.domain.models.stock import SkuStock

router = APIRouter(tags=["stock"])


@router.get("/stock/{sku}")
async def get_sku_stock(sku: str, service: StockServiceDep) -> SkuStock:
    """Stock actual del SKU y las publicaciones que lo venden. 404 si el SKU no existe."""
    return await service.get_sku(sku)
