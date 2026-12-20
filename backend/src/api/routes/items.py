from fastapi import APIRouter, Request, Response

from src.api.pagination import Pagination, set_pagination_headers
from src.config.dependencies import PublicationsServiceDep
from src.domain.models.publications import Publication

router = APIRouter(tags=["items"])


@router.get("/items")
async def list_items(
    request: Request,
    response: Response,
    service: PublicationsServiceDep,
    pagination: Pagination,
) -> list[Publication]:
    """Publicaciones del vendedor (un "item" de Meli) con su estado y sus variaciones.

    La paginación va en `X-Total-Count` y `Link`.
    """
    page = await service.list_publications(pagination.page, pagination.page_size)
    set_pagination_headers(request, response, page)
    return page.items
