from datetime import timedelta

import pytest
from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria
from apps.cuentas.models import Paciente, Usuario

from .factories import PacienteFactory

pytestmark = pytest.mark.django_db
URL = "/api/auth/registro/"


@pytest.fixture
def datos():
    return {
        "email": "Ana.Perez@Example.com",
        "password": "Zorro-Azul-4471-xk",
        "nombre": "Ana",
        "apellido": "Pérez",
        "telefono": "+56912345678",
        "rut": "12.345.678-5",
        "fecha_nacimiento": "1985-03-20",
        "direccion": "Av. Providencia 1234",
        "comuna": "Providencia",
        "actividad": "Contadora",
        "telefono_contacto": "+56987654321",
    }


def test_registro_exitoso_crea_usuario_y_perfil(api_client, datos):
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 201
    assert respuesta.json()["email"] == "ana.perez@example.com"
    assert "password" not in respuesta.json()
    usuario = Usuario.objects.get(email="ana.perez@example.com")
    assert usuario.rol == Usuario.Rol.PACIENTE
    assert usuario.password.startswith("argon2$")
    assert usuario.paciente.rut == "12345678-5"


def test_el_registro_deja_constancia_en_la_auditoria(api_client, datos):
    api_client.post(URL, datos, format="json")
    registro = RegistroAuditoria.objects.get(accion=RegistroAuditoria.Accion.REGISTRO)
    assert registro.usuario.email == "ana.perez@example.com"


def test_correo_duplicado_sin_distinguir_mayusculas(api_client, datos):
    PacienteFactory(usuario__email="ana.perez@example.com")
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 400
    assert "email" in respuesta.json()


def test_rut_duplicado(api_client, datos):
    PacienteFactory(rut="12345678-5")
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 400
    assert "rut" in respuesta.json()


def test_rut_con_digito_verificador_incorrecto(api_client, datos):
    datos["rut"] = "12.345.678-9"
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 400
    assert "rut" in respuesta.json()


def test_clave_debil(api_client, datos):
    datos["password"] = "12345678"
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 400
    assert "password" in respuesta.json()


def test_fecha_de_nacimiento_futura(api_client, datos):
    datos["fecha_nacimiento"] = str(timezone.localdate() + timedelta(days=1))
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 400
    assert "fecha_nacimiento" in respuesta.json()


@pytest.mark.parametrize(
    "campo",
    ["telefono", "direccion", "comuna", "actividad", "telefono_contacto"],
)
def test_faltan_campos_obligatorios(api_client, datos, campo):
    del datos[campo]
    respuesta = api_client.post(URL, datos, format="json")
    assert respuesta.status_code == 400
    assert campo in respuesta.json()


def test_el_registro_guarda_los_datos_de_la_ficha(api_client, datos):
    api_client.post(URL, datos, format="json")
    usuario = Usuario.objects.get(email="ana.perez@example.com")
    assert usuario.telefono == "+56912345678"
    assert usuario.paciente.actividad == "Contadora"
    assert usuario.paciente.telefono_contacto == "+56987654321"


def test_un_registro_con_errores_no_deja_datos_a_medias(api_client, datos):
    datos["rut"] = "12.345.678-9"
    api_client.post(URL, datos, format="json")
    assert not Usuario.objects.filter(email="ana.perez@example.com").exists()
    assert Paciente.objects.count() == 0
