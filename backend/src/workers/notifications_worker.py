import asyncio
import logging
from collections.abc import Awaitable, Callable

from src.domain.models.notifications import ProcessOutcome

logger = logging.getLogger(__name__)

ProcessNext = Callable[[], Awaitable[ProcessOutcome | None]]


class NotificationsWorker:
    """Procesa la cola de notificaciones en segundo plano.

    Mientras haya notificaciones listas las procesa una tras otra. Con la cola vacía
    espera a que el webhook lo despierte (`wake`) o a que pase `poll_interval`, que
    es lo que levanta los reintentos programados a futuro.
    """

    def __init__(self, poll_interval: float, stop_timeout: float = 10.0) -> None:
        self._poll_interval = poll_interval
        self._stop_timeout = stop_timeout
        self._wake_event = asyncio.Event()
        self._stopping = False
        self._task: asyncio.Task[None] | None = None

    def start(self, process_next: ProcessNext) -> None:
        if self._task is not None:
            raise RuntimeError("El worker ya está corriendo")
        self._stopping = False
        self._task = asyncio.create_task(self._run(process_next), name="notifications-worker")
        logger.info("Worker de notificaciones iniciado")

    def wake(self) -> None:
        """Avisa que hay trabajo nuevo. No bloquea."""
        self._wake_event.set()

    async def stop(self) -> None:
        """Termina el procesamiento en curso y frena. Si tarda demasiado, lo cancela."""
        if self._task is None:
            return
        self._stopping = True
        self._wake_event.set()
        done, _ = await asyncio.wait({self._task}, timeout=self._stop_timeout)
        if not done:
            # A notification cancelled mid-processing stays in processing; its lease brings it back.
            logger.warning("El worker no terminó en %ss; se cancela", self._stop_timeout)
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        self._task = None
        logger.info("Worker de notificaciones detenido")

    async def _run(self, process_next: ProcessNext) -> None:
        while not self._stopping:
            # Clear before processing: a wake() that arrives meanwhile is not lost.
            self._wake_event.clear()
            try:
                outcome = await process_next()
            except Exception:
                # The loop never dies; the lease returns the notification to the queue.
                logger.exception("Error inesperado en el worker de notificaciones")
                outcome = None
            if outcome is None and not self._stopping:
                await self._wait_for_work()

    async def _wait_for_work(self) -> None:
        try:
            await asyncio.wait_for(self._wake_event.wait(), timeout=self._poll_interval)
        except TimeoutError:
            pass
