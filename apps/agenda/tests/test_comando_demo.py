from importlib import import_module
from io import StringIO

import pytest
from django.apps import apps
from django.core.management import CommandError, call_command

from apps.agenda.management.commands.cargar_datos_demo import TRATAMIENTOS
from apps.agenda.models import Tratamiento
from apps.agenda.tratamientos_demo import DESCRIPCIONES_DEMO
from apps.cuentas.tests.factories import ProfesionalFactory

from .factories import DisponibilidadFactory, TratamientoFactory

pytestmark = pytest.mark.django_db
CATALOGO = import_module("apps.agenda.migrations.0011_catalogo_con_precios_de_mercado")
DETALLES = import_module("apps.agenda.migrations.0012_descripciones_que_faltaban")
AJUSTE = import_module("apps.agenda.migrations.0013_ajuste_ortonixia_y_pie_sensible")


@pytest.fixture(autouse=True)
def catalogo_vacio():
    """Sin los tratamientos que carga la migración agenda/0011."""
    Tratamiento.objects.all().delete()


def _ejecutar(*args):
    salida = StringIO()
    call_command("cargar_datos_demo", *args, stdout=salida)
    return salida.getvalue()


def test_carga_los_tratamientos_de_ejemplo():
    _ejecutar()
    assert Tratamiento.objects.count() == len(TRATAMIENTOS)
    assert Tratamiento.objects.filter(activo=True).count() == len(TRATAMIENTOS)
    assert Tratamiento.objects.get(nombre="Ortonixia").precio == 15000
    con_detalle = Tratamiento.objects.exclude(descripcion_detallada="")
    assert set(con_detalle.values_list("nombre", flat=True)) == set(DESCRIPCIONES_DEMO)
    assert con_detalle.count() == len(TRATAMIENTOS)  # todos muestran "Conocer más"


def test_completa_el_detalle_de_un_tratamiento_existente_si_esta_vacio():
    tratamiento = TratamientoFactory(nombre="Podología básica", descripcion_detallada="")
    _ejecutar()
    tratamiento.refresh_from_db()
    assert tratamiento.descripcion_detallada


def test_repetirlo_no_duplica_ni_pisa_cambios():
    _ejecutar()
    tratamiento = Tratamiento.objects.get(nombre="Podología básica")
    tratamiento.precio = 1
    tratamiento.descripcion_detallada = "Detalle escrito por el podólogo."
    tratamiento.save()
    _ejecutar()
    assert Tratamiento.objects.count() == len(TRATAMIENTOS)
    tratamiento.refresh_from_db()
    assert tratamiento.precio == 1
    assert tratamiento.descripcion_detallada == "Detalle escrito por el podólogo."


def test_carga_horario_de_lunes_a_viernes_para_el_profesional():
    profesional = ProfesionalFactory()
    _ejecutar("--profesional", profesional.usuario.email)
    assert profesional.disponibilidades.count() == 10
    assert not profesional.disponibilidades.filter(dia_semana__gte=5).exists()


def test_una_segunda_ejecucion_no_duplica_el_horario():
    profesional = ProfesionalFactory()
    _ejecutar("--profesional", profesional.usuario.email)
    _ejecutar("--profesional", profesional.usuario.email)
    assert profesional.disponibilidades.count() == 10


def test_no_toca_a_un_profesional_que_ya_tiene_horario():
    profesional = ProfesionalFactory()
    DisponibilidadFactory(profesional=profesional)
    _ejecutar("--profesional", profesional.usuario.email)
    assert profesional.disponibilidades.count() == 1


def test_un_profesional_inexistente_da_error():
    with pytest.raises(CommandError):
        _ejecutar("--profesional", "nadie@example.com")


def test_la_migracion_del_catalogo_baja_los_precios_de_ejemplo_sin_pisar_otros():
    Tratamiento.objects.create(nombre="Tratamiento de hongos", duracion_min=45, precio=30000)
    Tratamiento.objects.create(nombre="Control de pie sensible", duracion_min=60, precio=40000)
    Tratamiento.objects.create(nombre="Ortonixia", duracion_min=40, precio=18000)
    CATALOGO.cargar(apps, None)
    CATALOGO.cargar(apps, None)  # repetirla no duplica
    precios = dict(Tratamiento.objects.values_list("nombre", "precio"))
    assert precios == {
        "Tratamiento de hongos": 22000,  # tenía el precio de ejemplo anterior: se baja
        "Control de pie sensible": 40000,  # el administrador lo cambió: no se toca
        "Ortonixia": 18000,  # ya existía: no se toca
        "Helotomía": 22000,
        "Curación simple": 7000,
    }


def test_la_migracion_completa_solo_las_descripciones_vacias():
    TratamientoFactory(nombre="Helotomía", descripcion_detallada="")
    TratamientoFactory(nombre="Ortonixia", descripcion_detallada="Texto del podólogo.")
    DETALLES.completar(apps, None)
    detalles = dict(Tratamiento.objects.values_list("nombre", "descripcion_detallada"))
    assert detalles == {
        "Helotomía": DESCRIPCIONES_DEMO["Helotomía"],
        "Ortonixia": "Texto del podólogo.",
    }


def test_el_ajuste_de_precios_no_pisa_los_del_administrador():
    TratamientoFactory(nombre="Ortonixia", precio=12000)
    TratamientoFactory(nombre="Control de pie sensible", precio=30000)
    AJUSTE.ajustar(apps, None)
    precios = dict(Tratamiento.objects.values_list("nombre", "precio"))
    assert precios == {"Ortonixia": 15000, "Control de pie sensible": 30000}
