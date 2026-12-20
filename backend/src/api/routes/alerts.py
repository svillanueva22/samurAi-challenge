from fastapi import APIRouter, Request, Response

from src.api.pagination import Pagination, set_pagination_headers
from src.config.dependencies import AlertsServiceDep
from src.domain.models.alerts import Alert, AlertFilters

router = APIRouter(tags=["alerts"])


@router.get("/alerts")
async def list_alerts(
    request: Request,
    response: Response,
    service: AlertsServiceDep,
    pagination: Pagination,
    resolved: bool | None = None,
) -> list[Alert]:
    """Alertas por fecha de creación descendente. La paginación va en `X-Total-Count` y `Link`."""
    page = await service.list_alerts(
        AlertFilters(resolved=resolved), pagination.page, pagination.page_size
    )
    set_pagination_headers(request, response, page)
    return page.items
