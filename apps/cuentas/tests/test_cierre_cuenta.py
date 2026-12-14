"""El paciente cierra su cuenta: queda desactivada, recibe su ficha en PDF y el admin revisa."""

from datetime import timedelta

import pytest
from django.core import mail
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, Notificacion
from apps.agenda.tests.factories import CitaFactory
from apps.auditoria.models import RegistroAuditoria
from apps.clinica.pdf import generar_pdf_ficha
from apps.clinica.tests.factories import AtencionClinicaFactory, FichaClinicaFactory
from apps.cuentas import services
from apps.cuentas.models import SolicitudCierre, Usuario
from apps.cuentas.tests.factories import CLAVE, PacienteFactory, UsuarioFactory

pytestmark = pytest.mark.django_db


def _cliente(usuario):
    cliente = Client()
    cliente.force_login(usuario)
    return cliente


def _admin():
    return UsuarioFactory(rol=Usuario.Rol.ADMIN, is_staff=True, is_superuser=True)


def _cerrar(paciente, motivo=""):
    cliente = _cliente(paciente.usuario)
    respuesta = cliente.post(reverse("web:paciente-cerrar-cuenta"), {"motivo": motivo})
    return cliente, respuesta


def test_el_perfil_tiene_el_boton_y_el_modal_explica_lo_que_pasa():
    paciente = PacienteFactory()
    cliente = _cliente(paciente.usuario)
    perfil = cliente.get(reverse("web:paciente-perfil")).content.decode()
    assert 'id="cerrar-cuenta"' in perfil
    modal = cliente.get(reverse("web:paciente-cerrar-cuenta")).content.decode()
    assert "Sí, cerrar mi cuenta" in modal and paciente.usuario.email in modal


def test_cerrar_la_cuenta_la_desactiva_envia_la_ficha_y_avisa_al_admin():
    admin = _admin()
    paciente = PacienteFactory()
    ficha = FichaClinicaFactory(paciente=paciente)
    AtencionClinicaFactory(ficha=ficha)
    futura = CitaFactory(
        paciente=paciente,
        estado=Cita.Estado.CONFIRMADA,
        inicio=timezone.now() + timedelta(days=10),
    )

    cliente, respuesta = _cerrar(paciente, motivo="Me cambio de ciudad")

    assert respuesta.status_code == 302 and respuesta["Location"] == reverse("web:entrar")
    paciente.usuario.refresh_from_db()
    assert not paciente.usuario.is_active
    # La sesión se cerró: el perfil ya no abre.
    assert cliente.get(reverse("web:paciente-perfil")).status_code == 302
    futura.refresh_from_db()
    assert futura.estado == Cita.Estado.CANCELADA

    solicitud = SolicitudCierre.objects.get()
    assert solicitud.estado == "pendiente" and solicitud.motivo == "Me cambio de ciudad"
    assert solicitud.citas_canceladas == 1 and solicitud.ficha_enviada

    correo = next(m for m in mail.outbox if m.to == [paciente.usuario.email] and m.attachments)
    nombre, contenido, tipo = correo.attachments[0]
    assert nombre == "ficha-clinica.pdf" and tipo == "application/pdf"
    assert contenido.startswith(b"%PDF") and b"/Encrypt" in contenido
    # El correo explica cómo abrirlo, pero nunca trae la clave escrita.
    assert "sin el dígito verificador" in correo.body
    assert services.clave_pdf_ficha(paciente.rut) not in correo.body

    aviso = Notificacion.objects.get(destinatario=admin, tipo="cierre_cuenta")
    assert "cerró su cuenta" in aviso.cuerpo
    acciones = set(RegistroAuditoria.objects.values_list("accion", flat=True))
    assert {"cerrar_cuenta", "enviar_ficha", "logout"} <= acciones


def test_sin_ficha_igual_se_cierra_y_el_correo_lo_explica():
    paciente = PacienteFactory()
    _cerrar(paciente)
    solicitud = SolicitudCierre.objects.get()
    assert not solicitud.ficha_enviada
    correo = next(m for m in mail.outbox if m.to == [paciente.usuario.email])
    assert not correo.attachments and "no hay ficha clínica" in correo.body


def test_no_se_cierra_con_una_cita_que_ya_no_se_puede_cancelar():
    paciente = PacienteFactory()
    CitaFactory(
        paciente=paciente,
        estado=Cita.Estado.CONFIRMADA,
        inicio=timezone.now() + timedelta(hours=3),
    )
    _, respuesta = _cerrar(paciente)
    assert respuesta.status_code == 200
    assert "ya no se puede cancelar" in respuesta.content.decode()
    paciente.usuario.refresh_from_db()
    assert paciente.usuario.is_active and not SolicitudCierre.objects.exists()


def test_al_entrar_con_la_cuenta_desactivada_ve_a_quien_contactar(settings):
    settings.CONSULTA_CORREO = "contacto@consulta.example"
    paciente = PacienteFactory()
    _cerrar(paciente)
    datos = {"accion": "entrar", "email": paciente.usuario.email}

    bien = Client().post(reverse("web:entrar"), {**datos, "password": CLAVE}).content.decode()
    assert "Tu cuenta está desactivada" in bien and "contacto@consulta.example" in bien

    # Con otra contraseña no se revela que la cuenta existe ni que está desactivada.
    mal = Client().post(reverse("web:entrar"), {**datos, "password": "otra-clave"})
    html = mal.content.decode()
    assert "Correo o contraseña incorrectos." in html and "desactivada" not in html


def test_el_admin_aprueba_y_la_cuenta_sigue_desactivada_sin_borrarse():
    admin = _admin()
    paciente = PacienteFactory()
    _cerrar(paciente)
    solicitud = SolicitudCierre.objects.get()
    services.aprobar_cierre(solicitud=solicitud, admin=admin)
    solicitud.refresh_from_db()
    paciente.usuario.refresh_from_db()
    assert solicitud.estado == "aprobada" and solicitud.revisada_por == admin
    assert not paciente.usuario.is_active
    assert Usuario.objects.filter(pk=paciente.usuario.pk).exists()
    aviso = Notificacion.objects.get(destinatario=paciente.usuario, tipo="cierre_cuenta")
    assert aviso.asunto == "Tu cuenta quedó cerrada"
    with pytest.raises(Exception, match="ya fue revisada"):
        services.rechazar_cierre(solicitud=solicitud, admin=admin)


def test_el_admin_rechaza_desde_el_panel_y_la_cuenta_se_reactiva():
    admin = _admin()
    paciente = PacienteFactory()
    _cerrar(paciente)
    solicitud = SolicitudCierre.objects.get()
    cliente = _cliente(admin)
    inicio = cliente.get(reverse("admin:index")).content.decode()
    assert "cierre de cuenta por revisar" in inicio

    url = reverse("admin:cuentas_solicitudcierre_change", args=[solicitud.pk])
    assert "Rechazar y reactivar la cuenta" in cliente.get(url).content.decode()
    respuesta = cliente.post(url, {"_rechazar": "1", "observacion": "Lo cerró por error"})
    assert respuesta.status_code == 302
    solicitud.refresh_from_db()
    paciente.usuario.refresh_from_db()
    assert solicitud.estado == "rechazada" and paciente.usuario.is_active
    aviso = Notificacion.objects.get(destinatario=paciente.usuario, tipo="cierre_cuenta")
    assert "Lo cerró por error" in aviso.cuerpo


def test_solo_un_paciente_puede_cerrar_su_cuenta():
    podologo = UsuarioFactory(rol=Usuario.Rol.PROFESIONAL)
    respuesta = _cliente(podologo).post(reverse("web:paciente-cerrar-cuenta"))
    assert respuesta.status_code in (302, 403)
    podologo.refresh_from_db()
    assert podologo.is_active


def test_el_pdf_de_la_ficha_sin_clave_se_genera():
    ficha = FichaClinicaFactory()
    AtencionClinicaFactory(ficha=ficha)
    pdf = generar_pdf_ficha(ficha)
    assert pdf.startswith(b"%PDF") and b"/Encrypt" not in pdf
    assert services.clave_pdf_ficha("12.345.678-5") == "12345678"
