class AppError(Exception):
    """Base de todos los errores propios de la aplicación."""


class ExternalAPIError(AppError):
    """Un servicio externo (la API de Meli) falló o no respondió.

    Es un error transitorio: el webhook responde 502 para que Meli reintente.
    """
