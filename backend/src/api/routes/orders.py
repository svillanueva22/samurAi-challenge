from fastapi import APIRouter, Request, Response

from src.api.pagination import Pagination, set_pagination_headers
from src.config.dependencies import OrdersServiceDep
from src.domain.models.orders import LogisticType, Order, OrderFilters, OrderStatus

router = APIRouter(tags=["orders"])


@router.get("/orders")
async def list_orders(
    request: Request,
    response: Response,
    service: OrdersServiceDep,
    pagination: Pagination,
    status: OrderStatus | None = None,
    logistic_type: LogisticType | None = None,
) -> list[Order]:
    """Órdenes por fecha de creación descendente. La paginación va en `X-Total-Count` y `Link`."""
    page = await service.list_orders(
        OrderFilters(status=status, logistic_type=logistic_type),
        pagination.page,
        pagination.page_size,
    )
    set_pagination_headers(request, response, page)
    return page.items
