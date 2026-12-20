"""Lectura de archivos JSON locales y mapeo de sus errores a las excepciones de la app."""

import asyncio
import json
from pathlib import Path
from typing import Any

from src.shared.exceptions import InvalidExternalResponseError


async def read_json(path: Path) -> Any:
    """Lee un archivo JSON sin bloquear el event loop.

    Raises:
        InvalidExternalResponseError: el archivo no existe, no se puede leer o no es JSON válido.
    """
    try:
        text = await asyncio.to_thread(path.read_text, encoding="utf-8")
    except OSError as exc:
        raise InvalidExternalResponseError(
            f"No se pudo leer el archivo {path.name}: {exc}"
        ) from exc
    except UnicodeDecodeError as exc:
        raise InvalidExternalResponseError(
            f"El archivo {path.name} no es texto UTF-8 válido: {exc}"
        ) from exc

    try:
        return json.loads(text)
    except ValueError as exc:
        raise InvalidExternalResponseError(
            f"El archivo {path.name} no es JSON válido: {exc}"
        ) from exc
