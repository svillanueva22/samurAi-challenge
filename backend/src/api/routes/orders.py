from fastapi import APIRouter, Request, Response

from src.api.pagination import Pagination, set_pagination_headers
from src.config.dependencies import OrdersServiceDep
from src.domain.models.orders import (
    ListedOrder,
    LogisticType,
    OrderFilters,
    OrderStatus,
    UnfulfillableOrder,
)

router = APIRouter(tags=["orders"])


@router.get("/orders")
async def list_orders(
    request: Request,
    response: Response,
    service: OrdersServiceDep,
    pagination: Pagination,
    status: OrderStatus | None = None,
    logistic_type: LogisticType | None = None,
) -> list[ListedOrder]:
    """Órdenes por fecha de creación descendente, con su situación de despacho
    (`fulfillment_status`). La paginación va en `X-Total-Count` y `Link`."""
    page = await service.list_orders(
        OrderFilters(status=status, logistic_type=logistic_type),
        pagination.page,
        pagination.page_size,
    )
    set_pagination_headers(request, response, page)
    return page.items


@router.get("/orders/unfulfillable")
async def list_unfulfillable_orders(
    request: Request, response: Response, service: OrdersServiceDep, pagination: Pagination
) -> list[UnfulfillableOrder]:
    """Órdenes pagas que no se pueden cumplir por falta de stock (alerta abierta), por alerta
    más reciente, con su fecha límite. La paginación va en `X-Total-Count` y `Link`."""
    page = await service.list_unfulfillable(pagination.page, pagination.page_size)
    set_pagination_headers(request, response, page)
    return page.items
