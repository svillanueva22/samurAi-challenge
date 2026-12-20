"""Requests a la API de Meli y mapeo de sus errores a las excepciones de la app."""

from typing import Any

import httpx

from src.shared.exceptions import ExternalAPIError, InvalidExternalResponseError, NotFoundError

# 429 (rate limit) and 5xx are transient: retrying makes sense.
_TRANSIENT_STATUS = 429


async def get_json(client: httpx.AsyncClient, path: str) -> Any:
    """GET a la API de Meli. Devuelve el body JSON de una respuesta 2xx.

    Raises:
        NotFoundError: 404.
        ExternalAPIError: 429, 5xx, timeout o error de red (transitorios).
        InvalidExternalResponseError: cualquier otro status, o un body que no es JSON.
    """
    try:
        response = await client.get(path)
    except httpx.TimeoutException as exc:
        raise ExternalAPIError(f"Meli no respondió a tiempo: GET {path}") from exc
    except httpx.TransportError as exc:
        raise ExternalAPIError(f"No se pudo conectar con Meli: GET {path}: {exc}") from exc

    status = response.status_code
    if status == 404:
        raise NotFoundError(f"Meli no encontró el recurso: GET {path}")
    if status == _TRANSIENT_STATUS or status >= 500:
        raise ExternalAPIError(f"Meli respondió {status}: GET {path}")
    if not response.is_success:
        raise InvalidExternalResponseError(f"Meli respondió {status}: GET {path}")

    try:
        return response.json()
    except ValueError as exc:
        raise InvalidExternalResponseError(
            f"Meli respondió un body que no es JSON: GET {path}"
        ) from exc
