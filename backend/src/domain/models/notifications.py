from enum import StrEnum

from pydantic import AwareDatetime, BaseModel, ConfigDict, Field

from src.domain.models.orders import SyncResult


class MarketplaceNotification(BaseModel):
    """Notificación que el marketplace manda al webhook.

    Avisa qué recurso cambió (`resource`), pero no trae el recurso: hay que ir a buscarlo.
    El `_id` del payload se recibe como `id`.
    """

    model_config = ConfigDict(frozen=True, validate_by_name=True, validate_by_alias=True)

    id: str = Field(alias="_id", min_length=1)
    resource: str
    user_id: int
    topic: str
    application_id: int
    attempts: int = Field(ge=1)  # marketplace delivery attempts, not ours
    sent: AwareDatetime
    received: AwareDatetime


class NotificationStatus(StrEnum):
    """Estado de una notificación en la cola.

    pending -> processing -> done | discarded | failed, o de vuelta a pending
    para reintentar. done, discarded y failed son terminales.
    """

    PENDING = "pending"
    PROCESSING = "processing"
    DONE = "done"
    DISCARDED = "discarded"
    FAILED = "failed"


class QueuedNotification(BaseModel):
    """Una notificación tomada de la cola para procesar."""

    model_config = ConfigDict(frozen=True)

    notification: MarketplaceNotification
    status: NotificationStatus
    attempts: int = Field(ge=0)  # our attempts to process it


class ReceiveResult(StrEnum):
    """Lo que respondió el webhook. IGNORED no se guarda en la cola."""

    ENQUEUED = "enqueued"
    DUPLICATE = "duplicate"
    IGNORED = "ignored"


class ProcessOutcome(BaseModel):
    """Resultado de procesar una notificación de la cola."""

    model_config = ConfigDict(frozen=True)

    notification_id: str
    status: NotificationStatus  # the status the notification ended up in
    sync: SyncResult | None = None  # only when the order was synced (DONE)
    next_attempt_at: AwareDatetime | None = None
    error: str | None = None
