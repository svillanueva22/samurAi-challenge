from pathlib import Path

from pydantic import AwareDatetime, BaseModel, ValidationError

from src.adapters.files.json_file import read_json
from src.domain.models.stock import StockSnapshot
from src.domain.ports.warehouse_stock_port import WarehouseStockPort
from src.shared.exceptions import InvalidExternalResponseError


class StockFile(BaseModel):
    """Formato crudo de `stock.json`."""

    seller_id: int
    as_of: AwareDatetime
    stock: dict[str, int]


class JsonWarehouseStockAdapter(WarehouseStockPort):
    """Lee el conteo del depósito del vendedor desde un archivo local (`stock.json`).

    El archivo es `{"seller_id": int, "as_of": "<fecha ISO con zona>", "stock": {"SKU": int}}`.
    """

    def __init__(self, path: Path) -> None:
        self._path = path

    async def get_snapshot(self) -> StockSnapshot:
        payload = await read_json(self._path)
        try:
            raw = StockFile.model_validate(payload)
            return StockSnapshot(seller_id=raw.seller_id, as_of=raw.as_of, quantities=raw.stock)
        except ValidationError as exc:
            raise InvalidExternalResponseError(
                f"El archivo {self._path.name} no tiene el formato esperado: {exc}"
            ) from exc
