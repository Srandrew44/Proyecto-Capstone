"""Cliente de Webpay Plus (Transbank). Es la única pieza que habla con Transbank.

En ambiente de integración usa el código de comercio y la llave públicos de Transbank (no se
mueve dinero real). En producción se necesitan los del comercio, por variables de entorno.
Las pruebas reemplazan estas funciones: nunca llaman a Transbank.
"""

import requests
from django.conf import settings
from transbank.common.integration_api_keys import IntegrationApiKeys
from transbank.common.integration_commerce_codes import IntegrationCommerceCodes
from transbank.common.integration_type import IntegrationType
from transbank.common.options import WebpayOptions
from transbank.error.transbank_error import TransbankError
from transbank.webpay.webpay_plus.transaction import Transaction

PRODUCCION = "produccion"


class ErrorWebpay(Exception):
    """Transbank respondió con error o no respondió."""


def _transaccion() -> Transaction:
    if settings.TRANSBANK_AMBIENTE == PRODUCCION:
        opciones = WebpayOptions(
            settings.TRANSBANK_CODIGO_COMERCIO,
            settings.TRANSBANK_API_KEY,
            IntegrationType.LIVE,
            settings.TRANSBANK_TIMEOUT,
        )
    else:
        opciones = WebpayOptions(
            settings.TRANSBANK_CODIGO_COMERCIO or IntegrationCommerceCodes.WEBPAY_PLUS,
            settings.TRANSBANK_API_KEY or IntegrationApiKeys.WEBPAY,
            IntegrationType.TEST,
            settings.TRANSBANK_TIMEOUT,
        )
    return Transaction(opciones)


def _llamar(metodo, *args) -> dict:
    try:
        return getattr(_transaccion(), metodo)(*args)
    except (TransbankError, requests.RequestException) as exc:
        raise ErrorWebpay(str(exc)[:500]) from exc


def crear(*, orden_compra: str, sesion: str, monto: int, url_retorno: str) -> dict:
    """Abre una transacción. Devuelve {"token", "url"}: el navegador se envía a esa url."""
    return _llamar("create", orden_compra, sesion, monto, url_retorno)


def confirmar(token: str) -> dict:
    """Confirma (commit) la transacción al volver de Webpay. Solo así queda cobrada."""
    return _llamar("commit", token)


def reembolsar(token: str, monto: int) -> dict:
    """Anula o reversa un pago confirmado. Devuelve {"type": "REVERSED" | "NULLIFIED", ...}."""
    return _llamar("refund", token, monto)
