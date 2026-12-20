from dataclasses import dataclass
from typing import Annotated, Any

from fastapi import Depends, Query, Request, Response

from src.shared.pagination import Page, build_link_header

DEFAULT_PAGE_SIZE = 20
MAX_PAGE_SIZE = 100


@dataclass(frozen=True)
class PaginationParams:
    page: int
    page_size: int


def get_pagination(
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=MAX_PAGE_SIZE)] = DEFAULT_PAGE_SIZE,
) -> PaginationParams:
    return PaginationParams(page=page, page_size=page_size)


Pagination = Annotated[PaginationParams, Depends(get_pagination)]


def set_pagination_headers(request: Request, response: Response, page: Page[Any]) -> None:
    """Escribe `X-Total-Count` y `Link` a partir de la página efectiva (ya clampeada)."""
    response.headers["X-Total-Count"] = str(page.total)
    response.headers["Link"] = build_link_header(
        request.url.path, request.query_params.multi_items(), page
    )
