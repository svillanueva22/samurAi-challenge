from fastapi import APIRouter, Response, status

from src.config.dependencies import OrdersServiceDep
from src.domain.models.orders import Order

router = APIRouter(tags=["dispatch"])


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
