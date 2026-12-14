"""El podólogo pide cambiar sus tratamientos y el administrador lo aprueba o lo rechaza.
Mientras tanto, los pacientes ven y reservan solo lo aprobado."""

from datetime import timedelta

import pytest
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.agenda import selectors as agenda
from apps.agenda import services as agenda_servicios
from apps.agenda.tests.factories import DisponibilidadFactory, TratamientoFactory
from apps.auditoria.models import RegistroAuditoria
from apps.clinica.tests.factories import ConsentimientoFactory
from apps.cuentas import services
from apps.cuentas.models import SolicitudTratamientos, Usuario
from apps.cuentas.tests.factories import ProfesionalFactory, UsuarioFactory

pytestmark = pytest.mark.django_db


def _cliente(usuario):
    cliente = Client()
    cliente.force_login(usuario)
    return cliente


def _admin():
    return UsuarioFactory(rol=Usuario.Rol.ADMIN, is_staff=True, is_superuser=True)


@pytest.fixture
def datos():
    podologo = ProfesionalFactory()
    basica, hongos, helotomia = (TratamientoFactory(nombre=n) for n in ("Básica", "Hongos", "Helo"))
    podologo.tratamientos.set([basica])
    return podologo, basica, hongos, helotomia


def _pedir(podologo, *tratamientos):
    return _cliente(podologo.usuario).post(
        reverse("web:podologo-mis-tratamientos"),
        {"tratamientos": [str(t.pk) for t in tratamientos]},
    )


def test_el_cambio_queda_pendiente_y_el_paciente_sigue_viendo_lo_aprobado(datos):
    podologo, basica, hongos, _ = datos
    _pedir(podologo, basica, hongos)
    assert list(podologo.tratamientos.all()) == [basica]
    solicitud = SolicitudTratamientos.objects.get()
    assert solicitud.estado == "pendiente"
    assert solicitud.diferencia() == ([hongos], [])
    publico = Client().get(reverse("web:profesional-publico", args=[podologo.pk])).content.decode()
    assert "Hongos" not in publico
    perfil = _cliente(podologo.usuario).get(reverse("web:podologo-perfil")).content.decode()
    assert "data-solicitud-pendiente" in perfil and "Agrega: Hongos" in perfil
    assert RegistroAuditoria.objects.filter(accion="solicitar_tratamientos").exists()


def test_volver_a_cambiar_reemplaza_la_pendiente_y_pedir_lo_mismo_la_descarta(datos):
    podologo, basica, hongos, helotomia = datos
    _pedir(podologo, basica, hongos)
    _pedir(podologo, helotomia)
    solicitud = SolicitudTratamientos.objects.get()
    assert solicitud.diferencia() == ([helotomia], [basica])
    _pedir(podologo, basica)
    assert not SolicitudTratamientos.objects.exists()


def test_el_admin_aprueba_desde_el_panel_y_el_paciente_ve_la_lista_nueva(datos):
    podologo, basica, hongos, _ = datos
    _pedir(podologo, hongos)
    solicitud = SolicitudTratamientos.objects.get()
    admin = _admin()
    url = reverse("admin:cuentas_solicitudtratamientos_change", args=[solicitud.pk])
    assert "Aprobar cambio" in _cliente(admin).get(url).content.decode()
    respuesta = _cliente(admin).post(url, {"observacion": "", "_aprobar": "1"})
    assert respuesta.status_code == 302
    solicitud.refresh_from_db()
    assert solicitud.estado == "aprobada" and solicitud.revisada_por == admin
    assert list(podologo.tratamientos.all()) == [hongos]
    publico = Client().get(reverse("web:profesional-publico", args=[podologo.pk])).content.decode()
    assert "Hongos" in publico
    registro = RegistroAuditoria.objects.get(accion="aprobar_tratamientos")
    assert registro.detalle == {"agrega": ["Hongos"], "quita": ["Básica"]}


def test_el_rechazo_mantiene_la_lista_y_el_podologo_ve_el_motivo(datos):
    podologo, basica, hongos, _ = datos
    _pedir(podologo, basica, hongos)
    solicitud = SolicitudTratamientos.objects.get()
    url = reverse("admin:cuentas_solicitudtratamientos_change", args=[solicitud.pk])
    _cliente(_admin()).post(url, {"observacion": "Falta el certificado.", "_rechazar": "1"})
    solicitud.refresh_from_db()
    assert solicitud.estado == "rechazada"
    assert list(podologo.tratamientos.all()) == [basica]
    perfil = _cliente(podologo.usuario).get(reverse("web:podologo-perfil")).content.decode()
    assert "data-solicitud-rechazada" in perfil and "Falta el certificado." in perfil
    with pytest.raises(ValidationError):
        services.aprobar_solicitud_tratamientos(solicitud=solicitud, admin=_admin())


def test_el_admin_tambien_decide_con_la_accion_de_la_lista(datos):
    podologo, _, hongos, _ = datos
    _pedir(podologo, hongos)
    _cliente(_admin()).post(
        reverse("admin:cuentas_solicitudtratamientos_changelist"),
        {"action": "aprobar", "_selected_action": [str(SolicitudTratamientos.objects.get().pk)]},
    )
    assert list(podologo.tratamientos.all()) == [hongos]


def test_la_reserva_ofrece_solo_lo_aprobado(datos):
    podologo, basica, hongos, _ = datos
    otro = ProfesionalFactory()  # sin lista aprobada: ofrece todo el catálogo
    assert list(agenda.tratamientos_de(podologo)) == [basica]
    assert set(agenda.tratamientos_de(otro)) >= {basica, hongos}
    assert agenda.realiza(otro, hongos) and not agenda.realiza(podologo, hongos)

    for dia in range(7):
        DisponibilidadFactory(profesional=podologo, dia_semana=dia)
    paciente = ConsentimientoFactory().paciente
    libres = agenda_servicios.horarios_libres(
        profesional=podologo,
        tratamiento=hongos,
        desde=timezone.localdate() + timedelta(days=2),
        hasta=timezone.localdate() + timedelta(days=9),
    )
    with pytest.raises(ValidationError, match="no realiza"):
        agenda_servicios.reservar_cita(
            paciente=paciente, profesional=podologo, tratamiento=hongos, inicio=libres[0]
        )

    pagina = _cliente(paciente.usuario).get(
        reverse("web:paciente-reservar"), {"profesional": str(podologo.pk)}
    )
    html = pagina.content.decode()
    assert "Básica" in html and "Hongos" not in html


def test_el_podologo_recibe_un_correo_con_la_decision(datos):
    from apps.agenda.models import Notificacion

    podologo, basica, hongos, _ = datos
    _pedir(podologo, basica, hongos)
    solicitud = SolicitudTratamientos.objects.get()
    services.rechazar_solicitud_tratamientos(
        solicitud=solicitud, admin=_admin(), observacion="Falta el certificado."
    )
    aviso = Notificacion.objects.get(destinatario=podologo.usuario, tipo="tratamientos")
    assert "no aprobado" in aviso.asunto and "Falta el certificado." in aviso.cuerpo

    _pedir(podologo, hongos)
    services.aprobar_solicitud_tratamientos(
        solicitud=SolicitudTratamientos.objects.get(estado="pendiente"), admin=_admin()
    )
    aprobado = Notificacion.objects.filter(tipo="tratamientos").latest("creada_en")
    assert "aprobado" in aprobado.asunto and "Hongos" in aprobado.cuerpo
