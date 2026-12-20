class AppError(Exception):
    """Base de todos los errores propios de la aplicación."""


class NotFoundError(AppError):
    """El recurso pedido no existe."""


class ExternalAPIError(AppError):
    """Un servicio externo (la API de Meli) falló o no respondió.

    Es un error transitorio: quien lo reciba puede reintentar.
    """
