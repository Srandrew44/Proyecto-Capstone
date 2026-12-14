from datetime import time

import pytest

from apps.agenda.selectors import datos_consulta, horario_atencion
from apps.agenda.tests.factories import DisponibilidadFactory
from apps.cuentas.tests.factories import CLAVE, PacienteFactory, ProfesionalFactory

pytestmark = pytest.mark.django_db
URL = "/api/consulta/"


def _entrar(cliente, usuario):
    cliente.post("/api/auth/login/", {"email": usuario.email, "password": CLAVE}, format="json")


def test_la_consulta_exige_sesion(api_client):
    assert api_client.get(URL).status_code == 403


@pytest.mark.parametrize("fabrica", [PacienteFactory, ProfesionalFactory])
def test_cualquier_usuario_con_sesion_ve_la_consulta(api_client, settings, fabrica):
    settings.CONSULTA_NOMBRE = "Consulta Podológica Demo"
    settings.CONSULTA_DIRECCION = "Av. Siempre Viva 742"
    settings.CONSULTA_COMUNA = "Ñuñoa"
    settings.CONSULTA_INDICACIONES = "Oficina 12, segundo piso"
    settings.CONSULTA_TELEFONO = "+56 2 2345 6789"
    settings.CONSULTA_CORREO = "contacto@consulta.example"
    settings.CONSULTA_HORARIO = "Lunes a viernes de 9:00 a 18:00"
    _entrar(api_client, fabrica().usuario)
    respuesta = api_client.get(URL)
    assert respuesta.status_code == 200
    assert respuesta.json() == {
        "nombre": "Consulta Podológica Demo",
        "direccion": "Av. Siempre Viva 742",
        "comuna": "Ñuñoa",
        "indicaciones": "Oficina 12, segundo piso",
        "telefono": "+56 2 2345 6789",
        "correo": "contacto@consulta.example",
        "horario": "Lunes a viernes de 9:00 a 18:00",
        "ubicacion": "Av. Siempre Viva 742, Ñuñoa",
    }


def _tramo(profesional, dia, inicio, fin, **extra):
    DisponibilidadFactory(
        profesional=profesional,
        dia_semana=dia,
        hora_inicio=time(*inicio),
        hora_fin=time(*fin),
        **extra,
    )


def test_sin_horario_configurado_se_calcula_desde_los_podologos(settings):
    settings.CONSULTA_HORARIO = ""
    uno, otro = ProfesionalFactory(), ProfesionalFactory()
    for dia in range(5):
        _tramo(uno, dia, (9, 0), (14, 0))
        _tramo(otro, dia, (13, 0), (19, 30))
    _tramo(uno, 5, (9, 0), (13, 0))
    _tramo(otro, 6, (10, 0), (12, 0), activa=False)  # inactivo: no cuenta
    assert datos_consulta()["horario"] == (
        "Lunes a viernes de 9:00 a 19:30 · Sábado de 9:00 a 13:00"
    )


def test_el_horario_calculado_separa_dias_con_horas_distintas(settings):
    settings.CONSULTA_HORARIO = ""
    podologo = ProfesionalFactory()
    _tramo(podologo, 0, (9, 0), (18, 0))
    _tramo(podologo, 1, (9, 0), (18, 0))
    _tramo(podologo, 3, (9, 0), (18, 0))
    assert horario_atencion() == "Lunes y martes de 9:00 a 18:00 · Jueves de 9:00 a 18:00"


def test_el_horario_configurado_manda_sobre_el_calculado(settings):
    settings.CONSULTA_HORARIO = "Previa reserva"
    _tramo(ProfesionalFactory(), 0, (9, 0), (18, 0))
    assert datos_consulta()["horario"] == "Previa reserva"


def test_sin_direccion_la_ubicacion_es_la_comuna(settings):
    settings.CONSULTA_DIRECCION = ""
    settings.CONSULTA_COMUNA = "Providencia, Santiago"
    assert datos_consulta()["ubicacion"] == "Providencia, Santiago"
