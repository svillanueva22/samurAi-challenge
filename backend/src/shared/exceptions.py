class AppError(Exception):
    """Base de todos los errores propios de la aplicación."""


class NotFoundError(AppError):
    """El recurso pedido no existe."""


class ExternalAPIError(AppError):
    """Un servicio externo (por ejemplo, el marketplace) falló o no respondió.

    Es un error transitorio: quien lo reciba puede reintentar.
    """


class InvalidExternalResponseError(AppError):
    """Un servicio externo respondió algo que no podemos usar.

    Un 4xx distinto de 404 y 429, o un payload que no respeta el formato esperado.
    Es un error permanente: reintentar no lo arregla.
    """


class ConflictError(AppError):
    """Una escritura concurrente cambió los datos que se habían leído.

    Quien lo reciba puede volver a leer, revalidar y reintentar.
    """
