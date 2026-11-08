"""Páginas del pago: reservar lleva a Webpay, la vuelta confirma y el comprobante es privado."""

from datetime import timedelta

import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.agenda.horarios import horarios_libres
from apps.agenda.models import Cita
from apps.agenda.tests.factories import DisponibilidadFactory, TratamientoFactory
from apps.clinica.tests.factories import ConsentimientoFactory
from apps.cuentas.tests.factories import PacienteFactory, ProfesionalFactory
from apps.pagos.models import Pago

pytestmark = pytest.mark.django_db
HTMX = {"HTTP_HX_REQUEST": "true"}


def _cliente(usuario):
    cliente = Client()
    cliente.force_login(usuario)
    return cliente


@pytest.fixture
def reserva(webpay_falso):
    """Un paciente con consentimiento y los datos de una hora libre para reservar."""
    profesional = ProfesionalFactory()
    for dia in range(7):
        DisponibilidadFactory(profesional=profesional, dia_semana=dia)
    tratamiento = TratamientoFactory(precio=25000)
    paciente = PacienteFactory()
    ConsentimientoFactory(paciente=paciente)
    hoy = timezone.localdate()
    inicio = horarios_libres(
        profesional=profesional, tratamiento=tratamiento, desde=hoy, hasta=hoy + timedelta(days=30)
    )[0]
    datos = {
        "profesional": profesional.pk,
        "tratamiento": tratamiento.pk,
        "inicio": inicio.isoformat(),
    }
    return paciente, datos


def _reservar(paciente, datos):
    cliente = _cliente(paciente.usuario)
    respuesta = cliente.post(reverse("web:paciente-reservar"), datos, **HTMX)
    return cliente, respuesta, Cita.objects.get(paciente=paciente)


def test_reservar_lleva_a_la_pagina_de_pago(reserva):
    paciente, datos = reserva
    _, respuesta, cita = _reservar(paciente, datos)
    assert respuesta["HX-Redirect"] == reverse("web:pago-ir", args=[cita.pk])
    assert cita.estado == Cita.Estado.PENDIENTE_PAGO


def test_la_pagina_de_pago_envia_el_token_a_webpay(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    respuesta = cliente.get(reverse("web:pago-ir", args=[cita.pk]))
    html = respuesta.content.decode()
    cita.pago.refresh_from_db()
    assert 'action="https://webpay3gint.transbank.cl/webpayserver/initTransaction"' in html
    assert f'name="token_ws" value="{cita.pago.token}"' in html
    assert "$25.000" in html
    assert "web/js/pago" in html
    # La política de seguridad permite enviar ese formulario a Webpay.
    assert "https://webpay3gint.transbank.cl" in respuesta["Content-Security-Policy"]


def test_el_retorno_url_apunta_a_la_vista_de_retorno(reserva, webpay_falso):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    cliente.get(reverse("web:pago-ir", args=[cita.pk]))
    assert webpay_falso.creadas[0]["retorno"] == "http://testserver/pagos/webpay/retorno/"


def test_otro_paciente_no_ve_ni_paga_un_pago_ajeno(reserva):
    paciente, datos = reserva
    _, _, cita = _reservar(paciente, datos)
    intruso = _cliente(PacienteFactory().usuario)
    assert intruso.get(reverse("web:pago-ir", args=[cita.pk])).status_code == 404
    assert intruso.get(reverse("web:pago-resultado", args=[cita.pk])).status_code == 404


def test_la_vuelta_por_post_sin_sesion_ni_csrf_confirma_y_redirige(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    cliente.get(reverse("web:pago-ir", args=[cita.pk]))
    token = Pago.objects.get(cita=cita).token
    # Transbank vuelve desde su dominio: sin cookie de sesión y sin token CSRF.
    webpay = Client(enforce_csrf_checks=True)
    respuesta = webpay.post(reverse("web:pago-retorno"), {"token_ws": token})
    assert respuesta.status_code == 302
    assert respuesta.url == reverse("web:pago-resultado", args=[cita.pk])
    cita.refresh_from_db()
    assert cita.estado == Cita.Estado.CONFIRMADA
    comprobante = cliente.get(respuesta.url).content.decode()
    assert "¡Pago aprobado y cita confirmada!" in comprobante
    assert "1213" in comprobante
    assert "**** 6623" in comprobante
    assert "Crédito" in comprobante


def test_la_vuelta_por_get_tambien_funciona(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    cliente.get(reverse("web:pago-ir", args=[cita.pk]))
    token = Pago.objects.get(cita=cita).token
    respuesta = Client().get(reverse("web:pago-retorno"), {"token_ws": token})
    assert respuesta.url == reverse("web:pago-resultado", args=[cita.pk])


def test_si_anula_en_webpay_el_comprobante_lo_dice(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    cliente.get(reverse("web:pago-ir", args=[cita.pk]))
    token = Pago.objects.get(cita=cita).token
    respuesta = Client().post(
        reverse("web:pago-retorno"), {"TBK_TOKEN": token, "TBK_ORDEN_COMPRA": "x"}
    )
    html = cliente.get(respuesta.url).content.decode()
    assert "El pago no se completó" in html
    assert "Reservar otra vez" in html


def test_una_vuelta_desconocida_lleva_a_mis_citas():
    respuesta = Client().get(reverse("web:pago-retorno"))
    assert respuesta.url == reverse("web:paciente-citas")


def test_mis_citas_ofrece_completar_el_pago(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    html = cliente.get(reverse("web:paciente-citas")).content.decode()
    assert "Pendiente de pago" in html
    assert reverse("web:pago-ir", args=[cita.pk]) in html


def test_mis_citas_libera_una_reserva_vencida(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    Pago.objects.filter(cita=cita).update(vence_en=timezone.now() - timedelta(minutes=1))
    html = cliente.get(reverse("web:paciente-citas")).content.decode()
    cita.refresh_from_db()
    assert cita.estado == Cita.Estado.CANCELADA
    assert "Completar pago" not in html


def test_la_api_de_reserva_devuelve_donde_pagar(reserva, api_client):
    paciente, datos = reserva
    api_client.force_authenticate(paciente.usuario)
    respuesta = api_client.post("/api/citas/", datos, format="json")
    assert respuesta.status_code == 201
    cita = Cita.objects.get(paciente=paciente)
    assert respuesta.data["estado"] == "pendiente_pago"
    assert respuesta.data["pago_url"] == reverse("web:pago-ir", args=[cita.pk])


def test_el_boton_de_reserva_avisa_que_se_paga_con_webpay(reserva):
    paciente, datos = reserva
    html = (
        _cliente(paciente.usuario)
        .get(reverse("web:paciente-reservar"), datos, **HTMX)
        .content.decode()
    )
    assert "Confirmar y pagar con Webpay" in html


def test_el_modal_de_cancelar_avisa_el_reembolso(reserva):
    paciente, datos = reserva
    cliente, _, cita = _reservar(paciente, datos)
    cliente.get(reverse("web:pago-ir", args=[cita.pk]))
    Client().get(reverse("web:pago-retorno"), {"token_ws": Pago.objects.get(cita=cita).token})
    html = cliente.get(reverse("web:paciente-cancelar", args=[cita.pk]), **HTMX).content.decode()
    assert "Te devolveremos $25.000" in html
