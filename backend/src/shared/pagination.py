import math
from collections.abc import Sequence
from typing import Any, Generic, TypeVar
from urllib.parse import urlencode

from pydantic import BaseModel, ConfigDict, Field

T = TypeVar("T")

_PAGINATION_PARAMS = ("page", "page_size")


class Page(BaseModel, Generic[T]):
    """Una página de resultados.

    `page` es la página efectiva: si se pidió una mayor que la última, el adapter
    la ajusta a la última (clamp) y la devuelve acá.
    """

    model_config = ConfigDict(frozen=True)

    items: list[T]
    total: int = Field(ge=0)
    page: int = Field(ge=1)
    page_size: int = Field(ge=1)


def last_page(total: int, page_size: int) -> int:
    """Número de la última página. Sin resultados, la única página es la 1."""
    return max(1, math.ceil(total / page_size))


def build_link_header(path: str, query: Sequence[tuple[str, str]], page: Page[Any]) -> str:
    """Arma el header `Link` (RFC 8288) con first, prev, next y last.

    - `page` es la página efectiva (ya clampeada), no la pedida.
    - Los links son relativos a `path` y conservan los parámetros de `query`;
      solo reemplazan `page` y `page_size`.
    - `prev` va solo si no es la primera página, y `next` solo si no es la última.
    """
    last = last_page(page.total, page.page_size)
    if page.page > last:
        raise ValueError(f"La página {page.page} es posterior a la última ({last})")

    filters = [(key, value) for key, value in query if key not in _PAGINATION_PARAMS]

    def link(number: int, rel: str) -> str:
        params = [*filters, ("page", str(number)), ("page_size", str(page.page_size))]
        return f'<{path}?{urlencode(params)}>; rel="{rel}"'

    links = [link(1, "first")]
    if page.page > 1:
        links.append(link(page.page - 1, "prev"))
    if page.page < last:
        links.append(link(page.page + 1, "next"))
    links.append(link(last, "last"))
    return ", ".join(links)
