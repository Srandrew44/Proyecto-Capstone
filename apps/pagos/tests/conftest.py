import pytest

from integraciones import webpay


class WebpayFalso:
    """Reemplaza a Transbank en las pruebas: registra las llamadas y responde lo indicado."""

    def __init__(self):
        self.creadas = []
        self.reembolsos = []
        self.respuesta_commit = aprobado()
        self.falla_commit = False
        self.falla_reembolso = False
        self.falla_crear = False

    def crear(self, *, orden_compra, sesion, monto, url_retorno):
        if self.falla_crear:
            raise webpay.ErrorWebpay("sin conexión")
        token = f"tok{len(self.creadas):061d}"
        self.creadas.append({"orden": orden_compra, "monto": monto, "retorno": url_retorno})
        return {
            "token": token,
            "url": "https://webpay3gint.transbank.cl/webpayserver/initTransaction",
        }

    def confirmar(self, token):
        if self.falla_commit:
            raise webpay.ErrorWebpay("Invalid status")
        return self.respuesta_commit

    def reembolsar(self, token, monto):
        if self.falla_reembolso:
            raise webpay.ErrorWebpay("timeout")
        self.reembolsos.append((token, monto))
        return {"type": "REVERSED"}


def aprobado(**cambios):
    return {
        "status": "AUTHORIZED",
        "response_code": 0,
        "authorization_code": "1213",
        "payment_type_code": "VN",
        "installments_number": 0,
        "card_detail": {"card_number": "6623"},
        "transaction_date": "2030-01-04T12:00:00.000Z",
        **cambios,
    }


@pytest.fixture
def webpay_falso(monkeypatch, settings):
    settings.PAGOS_WEBPAY_ACTIVO = True
    settings.PAGOS_PLAZO_MIN = 15
    falso = WebpayFalso()
    monkeypatch.setattr(webpay, "crear", falso.crear)
    monkeypatch.setattr(webpay, "confirmar", falso.confirmar)
    monkeypatch.setattr(webpay, "reembolsar", falso.reembolsar)
    return falso
