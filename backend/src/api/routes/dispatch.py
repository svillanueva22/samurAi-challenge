from fastapi import APIRouter, Request, Response, status

from src.api.pagination import Pagination, set_pagination_headers
from src.config.dependencies import OrdersServiceDep
from src.domain.models.orders import Order, QueuedOrder

router = APIRouter(tags=["dispatch"])


@router.get("/dispatch")
async def list_dispatch_queue(
    request: Request, response: Response, service: OrdersServiceDep, pagination: Pagination
) -> list[QueuedOrder]:
    """La cola de despacho en orden de preparación (fecha límite, fecha de pago e id), con
    `due_status` según el día actual en Argentina. La paginación va en `X-Total-Count` y `Link`."""
    page = await service.list_dispatch_queue(pagination.page, pagination.page_size)
    set_pagination_headers(request, response, page)
    return page.items


@router.get(
    "/dispatch/next",
    response_model=Order,
    responses={status.HTTP_204_NO_CONTENT: {"description": "La cola está vacía."}},
)
async def next_dispatch(service: OrdersServiceDep) -> Order | Response:
    """Próxima orden a despachar, sin sacarla de la cola. `204` sin body si la cola está vacía."""
    order = await service.next_dispatch()
    if order is None:
        return Response(status_code=status.HTTP_204_NO_CONTENT)
    return order


@router.post("/dispatch/{order_id}/done")
async def mark_dispatched(order_id: int, service: OrdersServiceDep) -> Order:
    """Marca la orden como despachada. Es idempotente si ya lo estaba.

    `404` si no existe o nunca entró a la cola; `409` si se sacó a mano o ya no está `paid`.
    """
    return await service.mark_dispatched(order_id)


@router.delete("/dispatch/{order_id}", status_code=status.HTTP_204_NO_CONTENT)
async def remove_from_dispatch(order_id: int, service: OrdersServiceDep) -> None:
    """Saca la orden de la cola. Es idempotente si ya estaba sacada o ya no está `paid`.

    `404` si no existe o nunca entró a la cola; `409` si ya fue despachada.
    """
    await service.remove_from_dispatch(order_id)
