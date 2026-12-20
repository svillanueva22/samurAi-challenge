from fastapi import APIRouter, Request, Response

from src.api.pagination import Pagination, set_pagination_headers
from src.config.dependencies import StockServiceDep
from src.domain.models.stock import SkuStock, StockEntry

router = APIRouter(tags=["stock"])


@router.get("/stock")
async def list_stock(
    request: Request, response: Response, service: StockServiceDep, pagination: Pagination
) -> list[StockEntry]:
    """SKUs por stock ascendente (los que no tienen, primero) con dónde se vende cada uno.

    La paginación va en `X-Total-Count` y `Link`.
    """
    page = await service.list_stock(pagination.page, pagination.page_size)
    set_pagination_headers(request, response, page)
    return page.items


@router.get("/stock/{sku}")
async def get_sku_stock(sku: str, service: StockServiceDep) -> SkuStock:
    """Stock actual del SKU y las publicaciones que lo venden. 404 si el SKU no existe."""
    return await service.get_sku(sku)
