"""Dibujo de los pies: símbolos de la simbología podológica guardados con cada atención."""

import pytest
from django.core.exceptions import ValidationError
from django.db import IntegrityError

from apps.agenda.tests.factories import INICIO_BASE, CitaFactory
from apps.clinica.models import MarcaPie
from apps.clinica.services import MAX_MARCAS, corregir_atencion, registrar_atencion

from .factories import AtencionClinicaFactory, ConsentimientoFactory, FichaClinicaFactory

pytestmark = pytest.mark.django_db

MACERACION = {"simbolo": "maceracion", "vista": "planta_derecho", "x": 0.5, "y": 0.8}
HALLUX = {"simbolo": "hallux_valgus_incipiente", "vista": "dorso_izquierdo", "x": 0.2, "y": 0.1}


@pytest.fixture
def cita():
    cita = CitaFactory()
    ConsentimientoFactory(paciente=cita.paciente)
    FichaClinicaFactory(paciente=cita.paciente)
    return cita


def _registrar(cita, marcas):
    return registrar_atencion(
        profesional=cita.profesional,
        paciente=cita.paciente,
        tratamiento="Onicotomía",
        marcas=marcas,
    )


def test_la_atencion_guarda_sus_marcas(cita):
    atencion = _registrar(cita, [MACERACION, HALLUX])
    marcas = {(m.simbolo, m.vista, m.x, m.y) for m in atencion.marcas.all()}
    assert marcas == {
        ("maceracion", "planta_derecho", 0.5, 0.8),
        ("hallux_valgus_incipiente", "dorso_izquierdo", 0.2, 0.1),
    }


def test_sin_marcas_la_atencion_se_registra_igual(cita):
    assert _registrar(cita, []).marcas.count() == 0


@pytest.mark.parametrize(
    "marca",
    [
        {**MACERACION, "simbolo": "inventado"},
        {**MACERACION, "vista": "tobillo"},
        {**MACERACION, "x": 1.2},
        {**MACERACION, "y": -0.1},
        {"simbolo": "maceracion", "vista": "planta_derecho"},
    ],
)
def test_una_marca_invalida_no_guarda_nada(cita, marca):
    with pytest.raises(ValidationError):
        _registrar(cita, [MACERACION, marca])
    assert MarcaPie.objects.count() == 0


def test_hay_un_tope_de_marcas_por_atencion(cita):
    with pytest.raises(ValidationError):
        _registrar(cita, [MACERACION] * (MAX_MARCAS + 1))


def test_la_base_rechaza_una_marca_fuera_del_dibujo(cita):
    atencion = AtencionClinicaFactory(ficha=cita.paciente.ficha, profesional=cita.profesional)
    with pytest.raises(IntegrityError):
        MarcaPie.objects.create(
            atencion=atencion, simbolo="maceracion", vista="dorso_derecho", x=2, y=0
        )


def _atencion_con_marcas(cita):
    atencion = AtencionClinicaFactory(
        ficha=cita.paciente.ficha, profesional=cita.profesional, fecha=INICIO_BASE
    )
    MarcaPie.objects.create(atencion=atencion, **MACERACION)
    return atencion


def test_la_correccion_copia_las_marcas_si_no_las_cambia(cita):
    original = _atencion_con_marcas(cita)
    correccion = corregir_atencion(
        atencion=original, profesional=cita.profesional, motivo_correccion="Tipeo", tratamiento="X"
    )
    assert [m.simbolo for m in correccion.marcas.all()] == ["maceracion"]
    assert original.marcas.count() == 1  # la original conserva las suyas


def test_la_correccion_puede_reemplazar_las_marcas(cita):
    original = _atencion_con_marcas(cita)
    correccion = corregir_atencion(
        atencion=original,
        profesional=cita.profesional,
        motivo_correccion="Era el otro pie",
        marcas=[HALLUX],
    )
    assert [m.vista for m in correccion.marcas.all()] == ["dorso_izquierdo"]


def test_la_api_recibe_y_devuelve_las_marcas(api_client, cita):
    api_client.force_authenticate(cita.profesional.usuario)
    url = f"/api/pacientes/{cita.paciente.pk}/atenciones/"
    respuesta = api_client.post(
        url, {"tratamiento": "Onicotomía", "marcas": [MACERACION]}, format="json"
    )
    assert respuesta.status_code == 201
    assert respuesta.json()["marcas"] == [MACERACION]
    ficha = api_client.get(f"/api/pacientes/{cita.paciente.pk}/ficha/").json()
    assert ficha["atenciones"][0]["marcas"] == [MACERACION]


def test_la_api_rechaza_un_simbolo_desconocido(api_client, cita):
    api_client.force_authenticate(cita.profesional.usuario)
    url = f"/api/pacientes/{cita.paciente.pk}/atenciones/"
    marca = {**MACERACION, "simbolo": "inventado"}
    respuesta = api_client.post(url, {"tratamiento": "X", "marcas": [marca]}, format="json")
    assert respuesta.status_code == 400
