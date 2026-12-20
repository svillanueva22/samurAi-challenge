from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field


class AlertType(StrEnum):
    """Tipos de alerta que requieren atención del vendedor."""

    INSUFFICIENT_STOCK = "insufficient_stock"


class StockShortage(BaseModel):
    """Un SKU que no alcanzó para una orden."""

    model_config = ConfigDict(frozen=True)

    sku: str
    requested: int = Field(gt=0)
    available: int = Field(ge=0)  # 0 if the SKU does not exist


class Alert(BaseModel):
    model_config = ConfigDict(frozen=True)

    id: int
    order_id: int
    type: AlertType
    info: list[StockShortage] = Field(min_length=1)
    created_at: AwareDatetime
    resolved_at: AwareDatetime | None


class AlertFilters(BaseModel):
    model_config = ConfigDict(frozen=True)

    resolved: bool | None = None
