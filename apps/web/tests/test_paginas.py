import re
import uuid
from datetime import time
from io import StringIO

import pytest
from django.contrib.staticfiles import finders
from django.core.management import CommandError, call_command
from django.db.models import Q
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.agenda.models import Cita, Notificacion, Tratamiento
from apps.agenda.tests.factories import DisponibilidadFactory, TratamientoFactory
from apps.auditoria.models import RegistroAuditoria
from apps.clinica.models import AtencionClinica, Derivacion
from apps.clinica.tests.factories import ConsentimientoFactory
from apps.cuentas.models import Profesional, Usuario
from apps.cuentas.tests.factories import PacienteFactory, ProfesionalFactory, UsuarioFactory

pytestmark = pytest.mark.django_db

PAGINAS_PACIENTE = [
    "web:paciente-inicio",
    "web:paciente-reservar",
    "web:paciente-citas",
    "web:paciente-ficha",
    "web:paciente-consentimiento",
    "web:paciente-perfil",
    "web:notificaciones",
]
PAGINAS_PROFESIONAL = [
    "web:podologo-inicio",
    "web:podologo-agenda",
    "web:podologo-pacientes",
    "web:podologo-horario",
    "web:podologo-tratamientos",
    "web:podologo-perfil",
    "web:informes",
    "web:notificaciones",
]


def _cliente(usuario):
    cliente = Client()
    cliente.force_login(usuario)
    return cliente


@pytest.fixture
def paciente():
    return PacienteFactory().usuario


@pytest.fixture
def profesional():
    return ProfesionalFactory().usuario


@pytest.fixture
def admin():
    return UsuarioFactory(rol=Usuario.Rol.ADMIN)


# --- acceso ---


def test_la_portada_y_entrar_son_publicas():
    cliente = Client()
    assert cliente.get(reverse("web:portada")).status_code == 200
    respuesta = cliente.get(reverse("web:entrar"))
    assert respuesta.status_code == 200
    # El formulario lleva su token CSRF.
    assert "csrftoken" in respuesta.cookies


def test_la_portada_muestra_boton_y_dialogo_para_un_tratamiento_con_detalle():
    tratamiento = TratamientoFactory(
        descripcion="Corte y limado.",
        descripcion_detallada="Primero revisamos las uñas.\n\nLuego realizamos el corte.",
    )

    respuesta = Client().get(reverse("web:portada"))

    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert "Corte y limado." in html
    assert "Conocer más" in html
    assert f'data-abrir-dialogo="tratamiento-{tratamiento.pk}"' in html
    assert f'<dialog id="tratamiento-{tratamiento.pk}"' in html
    assert "<p>Primero revisamos las uñas.</p>\n\n<p>Luego realizamos el corte.</p>" in html


def test_la_portada_muestra_todos_los_tratamientos_activos():
    activos = TratamientoFactory.create_batch(8)
    oculto = TratamientoFactory(nombre="Tratamiento retirado", activo=False)

    html = Client().get(reverse("web:portada")).content.decode()

    assert all(tratamiento.nombre in html for tratamiento in activos)
    assert oculto.nombre not in html


def test_la_portada_omite_el_boton_cuando_el_tratamiento_no_tiene_detalle():
    Tratamiento.objects.all().delete()  # los que cargan las migraciones sí tienen detalle
    tratamiento = TratamientoFactory(descripcion_detallada="")

    respuesta = Client().get(reverse("web:portada"))

    assert respuesta.status_code == 200
    html = respuesta.content.decode()
    assert tratamiento.nombre in html
    assert "Conocer más" not in html
    assert f'<dialog id="tratamiento-{tratamiento.pk}"' not in html


@pytest.mark.parametrize("nombre", [*PAGINAS_PACIENTE, *PAGINAS_PROFESIONAL])
def test_sin_sesion_manda_a_entrar_y_vuelve_a_la_pagina(nombre):
    url = reverse(nombre)
    respuesta = Client().get(url)
    assert respuesta.status_code == 302
    assert respuesta.url == f"{reverse('web:entrar')}?next={url}"


@pytest.mark.parametrize("nombre", PAGINAS_PACIENTE)
def test_el_paciente_ve_sus_paginas(paciente, nombre):
    assert _cliente(paciente).get(reverse(nombre)).status_code == 200


@pytest.mark.parametrize("nombre", PAGINAS_PROFESIONAL)
def test_el_profesional_ve_sus_paginas(profesional, nombre):
    assert _cliente(profesional).get(reverse(nombre)).status_code == 200


def test_la_ficha_de_un_paciente_ajeno_no_existe_y_queda_auditada(profesional):
    paciente = uuid.uuid4()
    url = reverse("web:podologo-ficha", args=[paciente])
    respuesta = _cliente(profesional).get(url)
    assert respuesta.status_code == 404
    registro = RegistroAuditoria.objects.get(accion=RegistroAuditoria.Accion.ACCESO_DENEGADO)
    assert registro.recurso_id == paciente
    assert registro.usuario == profesional


@pytest.mark.parametrize("nombre", PAGINAS_PROFESIONAL[:-2] + ["web:podologo-ficha"])
def test_el_paciente_no_entra_a_paginas_del_profesional(paciente, nombre):
    args = [uuid.uuid4()] if nombre == "web:podologo-ficha" else []
    respuesta = _cliente(paciente).get(reverse(nombre, args=args))
    assert respuesta.status_code == 302
    assert respuesta.url == reverse("web:paciente-inicio")


@pytest.mark.parametrize("nombre", PAGINAS_PACIENTE[:-1])
def test_el_profesional_no_entra_a_paginas_del_paciente(profesional, nombre):
    respuesta = _cliente(profesional).get(reverse(nombre))
    assert respuesta.status_code == 302
    assert respuesta.url == reverse("web:podologo-inicio")


def test_el_administrador_ve_informes_y_no_el_modulo_del_podologo(admin):
    cliente = _cliente(admin)
    respuesta = cliente.get(reverse("web:informes"))
    assert respuesta.status_code == 200
    assert 'id="profesional"' in respuesta.content.decode()  # elige podólogo
    assert cliente.get(reverse("web:podologo-agenda")).url == reverse("web:informes")


@pytest.mark.parametrize(
    ("rol", "destino"),
    [("paciente", "web:paciente-inicio"), ("profesional", "web:podologo-inicio")],
)
def test_mi_panel_y_entrar_llevan_al_inicio_de_cada_rol(request, rol, destino):
    cliente = _cliente(request.getfixturevalue(rol))
    assert cliente.get(reverse("web:mi-panel")).url == reverse(destino)
    assert cliente.get(reverse("web:entrar")).url == reverse(destino)


def test_mi_panel_sin_sesion_manda_a_entrar():
    assert Client().get(reverse("web:mi-panel")).url == reverse("web:entrar")


def test_solo_el_administrador_elige_podologo_en_informes(profesional):
    contenido = _cliente(profesional).get(reverse("web:informes")).content.decode()
    assert 'id="profesional"' not in contenido


# --- contenido ---


def test_los_datos_del_usuario_se_muestran_escapados():
    paciente = PacienteFactory(usuario__nombre="<script>alert(1)</script>").usuario
    contenido = _cliente(paciente).get(reverse("web:paciente-inicio")).content.decode()
    assert "<script>alert(1)</script>" not in contenido
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in contenido


def test_el_perfil_del_paciente_muestra_sus_datos(paciente):
    contenido = _cliente(paciente).get(reverse("web:paciente-perfil")).content.decode()
    assert paciente.paciente.rut in contenido
    assert paciente.email in contenido


def test_el_menu_cambia_segun_el_rol(paciente, profesional):
    menu_paciente = _cliente(paciente).get(reverse("web:notificaciones")).content.decode()
    menu_profesional = _cliente(profesional).get(reverse("web:notificaciones")).content.decode()
    assert "Reservar hora" in menu_paciente and "Agenda del día" not in menu_paciente
    assert "Agenda del día" in menu_profesional and "Reservar hora" not in menu_profesional


@pytest.mark.parametrize("nombre", [*PAGINAS_PACIENTE, *PAGINAS_PROFESIONAL])
def test_los_archivos_estaticos_de_cada_pagina_existen(paciente, profesional, nombre):
    usuario = paciente if nombre in PAGINAS_PACIENTE else profesional
    contenido = _cliente(usuario).get(reverse(nombre)).content.decode()
    archivos = re.findall(r'(?:src|href)="/static/([^"?]+)', contenido)
    assert archivos
    for archivo in archivos:
        assert finders.find(archivo), archivo


# --- escenario de demostración ---


def test_el_escenario_demo_no_corre_sin_debug(settings):
    settings.DEBUG = False
    with pytest.raises(CommandError):
        call_command("cargar_escenario_demo", stdout=StringIO())


def test_el_escenario_demo_carga_datos_y_no_se_duplica(settings):
    settings.DEBUG = True
    call_command("cargar_escenario_demo", stdout=StringIO())
    assert Usuario.objects.filter(rol=Usuario.Rol.PROFESIONAL).count() == 5
    # Perfiles completos y visibles en la portada, con formación verificada.
    portada = Client().get(reverse("web:portada")).content.decode()
    for profesional in Profesional.objects.select_related("usuario"):
        assert profesional.titulo and profesional.descripcion
        assert profesional.tratamientos.exists()
        assert profesional.certificaciones_publicas().exists()
        assert profesional.numero_colegiado.startswith("DEMO-")
        assert profesional.usuario.apellido in portada
    assert Usuario.objects.filter(rol=Usuario.Rol.PACIENTE).count() == 5
    assert Cita.objects.filter(estado=Cita.Estado.REALIZADA).exists()
    assert AtencionClinica.objects.filter(corrige__isnull=False).count() == 1
    assert Derivacion.objects.count() == 1
    # Las futuras se reservan con el servicio: tienen su correo de confirmación.
    assert Notificacion.objects.filter(tipo=Notificacion.Tipo.RESERVA).exists()
    # Cada atención con cita dejó su cita realizada.
    assert (
        not AtencionClinica.objects.filter(cita__isnull=False)
        .exclude(cita__estado=Cita.Estado.REALIZADA)
        .exists()
    )

    citas = Cita.objects.count()
    salida = StringIO()
    call_command("cargar_escenario_demo", stdout=salida)
    assert "ya estaba cargado" in salida.getvalue()
    assert Cita.objects.count() == citas


def test_el_escenario_demo_suma_los_podologos_que_falten(settings, monkeypatch):
    """Una base con el escenario anterior recibe los podólogos nuevos sin tocar las citas."""
    from apps.web.management.commands import cargar_escenario_demo as escenario

    settings.DEBUG = True
    email = "javier.contreras.demo@example.com"
    sin_javier = [datos for datos in escenario.PROFESIONALES if datos[0] != email]
    monkeypatch.setattr(escenario, "PROFESIONALES", sin_javier)
    monkeypatch.setattr(escenario, "ATIENDE", [[0, 1, 2, 3], [3, 4], [2], [4]])
    call_command("cargar_escenario_demo", stdout=StringIO())
    monkeypatch.undo()
    # Como en la versión anterior: Camila sin perfil público.
    camila = Profesional.objects.get(usuario__email="podologa.demo@example.com")
    camila.certificaciones.all().delete()
    camila.tratamientos.clear()
    Profesional.objects.filter(pk=camila.pk).update(
        titulo="", descripcion="Texto propio", numero_colegiado="DEMO-ROJAS"
    )
    citas = Cita.objects.count()
    salida = StringIO()
    call_command("cargar_escenario_demo", stdout=salida)
    assert "se agregaron 1 podólogos" in salida.getvalue()
    assert Profesional.objects.filter(usuario__email=email).exists()
    camila.refresh_from_db()
    assert camila.titulo and camila.tratamientos.exists() and camila.certificaciones.exists()
    assert camila.descripcion == "Texto propio"  # lo editado no se pisa
    assert camila.numero_colegiado == "DEMO-104582"
    assert Cita.objects.count() == citas


def test_el_escenario_demo_con_pagos_activos_deja_las_citas_confirmadas(settings):
    """Con Webpay activo (como en desarrollo y en Render) las citas demo no deben quedar
    esperando un pago que nadie hará, ni chocar con el tope de una reserva sin pagar."""
    settings.DEBUG = True
    settings.PAGOS_WEBPAY_ACTIVO = True
    call_command("cargar_escenario_demo", stdout=StringIO())
    assert Cita.objects.filter(comentarios_paciente="Cita de demostración.").exists()
    assert not Cita.objects.filter(estado=Cita.Estado.PENDIENTE_PAGO).exists()


def test_el_panel_de_administracion_usa_el_diseno_de_mypodo():
    respuesta = Client().get(reverse("admin:login"))
    html = respuesta.content.decode()
    assert "web/css/admin.css" in html
    assert "MyPodo" in html and "Administración" in html
    # Sin modo oscuro: el sitio no lo tiene.
    assert "dark_mode.css" not in html


def test_cargar_historial_da_citas_pasadas_a_cada_podologo(settings):
    from apps.web.management.commands.cargar_historial import MARCA, SEPARACION

    TratamientoFactory(duracion_min=45)
    for _ in range(3):
        profesional = ProfesionalFactory()
        for dia in range(5):
            DisponibilidadFactory(
                profesional=profesional, dia_semana=dia, hora_inicio=time(9), hora_fin=time(18)
            )
    for _ in range(8):
        ConsentimientoFactory()
    sin_consentimiento = PacienteFactory()
    salida = StringIO()
    call_command("cargar_historial", stdout=salida)
    hoy = timezone.localdate()
    historial = Cita.objects.filter(comentarios_paciente=MARCA)
    for profesional in Profesional.objects.all():
        citas = historial.filter(profesional=profesional)
        assert citas.filter(estado=Cita.Estado.REALIZADA).count() >= 5, salida.getvalue()
        assert citas.filter(estado=Cita.Estado.CANCELADA).exists()
        for cita in citas:
            assert timezone.localdate(cita.inicio) < hoy
    realizadas = historial.filter(estado=Cita.Estado.REALIZADA)
    assert not realizadas.filter(atencion__isnull=True).exists()
    assert not realizadas.filter(paciente=sin_consentimiento).exists()
    assert RegistroAuditoria.objects.filter(
        accion=RegistroAuditoria.Accion.REAGENDAR_CITA, recurso_id__in=realizadas.values("pk")
    ).exists()

    # Nadie tiene dos citas (del historial o de antes, salvo canceladas) a menos de 2 semanas.
    for cita in historial:
        cerca = (
            Cita.objects.filter(
                paciente=cita.paciente,
                inicio__gt=cita.inicio - SEPARACION,
                inicio__lt=cita.inicio + SEPARACION,
            )
            .exclude(pk=cita.pk)
            .exclude(Q(estado=Cita.Estado.CANCELADA) & ~Q(comentarios_paciente=MARCA))
        )
        assert not cerca.exists(), (cita.inicio, list(cerca.values_list("inicio", flat=True)))

    # Otra vez: no duplica.
    total = Cita.objects.count()
    call_command("cargar_historial", stdout=StringIO())
    assert Cita.objects.count() == total

    # Con --rehacer borra el anterior (y sus atenciones) y carga uno nuevo.
    antes = set(historial.values_list("pk", flat=True))
    call_command("cargar_historial", "--rehacer", stdout=StringIO())
    assert not Cita.objects.filter(pk__in=antes).exists()
    assert not AtencionClinica.objects.filter(cita_id__in=antes).exists()
    assert historial.filter(estado=Cita.Estado.REALIZADA, atencion__isnull=False).exists()


def test_cargar_historial_agregar_suma_citas_en_dias_distintos(settings):
    from apps.web.management.commands.cargar_historial import MARCA, SEPARACION

    TratamientoFactory(duracion_min=45)
    for _ in range(3):
        profesional = ProfesionalFactory()
        for dia in range(5):
            DisponibilidadFactory(
                profesional=profesional, dia_semana=dia, hora_inicio=time(9), hora_fin=time(18)
            )
    for _ in range(12):
        ConsentimientoFactory()
    call_command("cargar_historial", stdout=StringIO())
    historial = Cita.objects.filter(comentarios_paciente=MARCA)
    antes = {p.pk: historial.filter(profesional=p).count() for p in Profesional.objects.all()}
    previas = set(historial.values_list("pk", flat=True))

    salida = StringIO()
    call_command("cargar_historial", "--agregar", "6", stdout=salida)
    nuevas = historial.exclude(pk__in=previas)
    for profesional in Profesional.objects.all():
        suyas = nuevas.filter(profesional=profesional)
        assert suyas.count() == 6, salida.getvalue()
        assert historial.filter(profesional=profesional).count() == antes[profesional.pk] + 6
        assert suyas.filter(estado=Cita.Estado.CANCELADA).count() == 1
        assert suyas.filter(estado=Cita.Estado.NO_ASISTIO).count() == 1
        assert suyas.filter(estado=Cita.Estado.REALIZADA, atencion__isnull=False).count() == 4
        # Cada cita nueva, sola en su día para ese podólogo.
        for cita in suyas:
            mismo_dia = Cita.objects.filter(
                profesional=profesional, inicio__date=timezone.localdate(cita.inicio)
            )
            assert mismo_dia.count() == 1
    assert RegistroAuditoria.objects.filter(
        accion=RegistroAuditoria.Accion.REAGENDAR_CITA, recurso_id__in=nuevas.values("pk")
    ).exists()
    # Nadie tiene dos citas (salvo canceladas) a menos de 2 semanas.
    for cita in nuevas.exclude(estado=Cita.Estado.CANCELADA):
        cerca = (
            Cita.objects.filter(
                paciente=cita.paciente,
                inicio__gt=cita.inicio - SEPARACION,
                inicio__lt=cita.inicio + SEPARACION,
            )
            .exclude(pk=cita.pk)
            .exclude(estado=Cita.Estado.CANCELADA)
        )
        assert not cerca.exists()


def test_cargar_pacientes_crea_seis_con_consentimiento_y_no_duplica():
    from apps.cuentas.models import Paciente
    from apps.web.management.commands.cargar_pacientes import DOMINIO

    salida = StringIO()
    call_command("cargar_pacientes", stdout=salida)
    pacientes = Paciente.objects.filter(usuario__email__endswith="@" + DOMINIO)
    assert pacientes.count() == 6
    assert "rosa.valenzuela@correodemo.cl" in salida.getvalue()
    for paciente in pacientes:
        assert paciente.consentimientos.filter(
            tipo="tratamiento_datos", revocado_en__isnull=True
        ).exists()
    # La contraseña mostrada sirve para entrar.
    linea = next(x for x in salida.getvalue().splitlines() if "rosa.valenzuela" in x)
    assert Client().login(email="rosa.valenzuela@correodemo.cl", password=linea.split()[-1])

    salida = StringIO()
    call_command("cargar_pacientes", stdout=salida)
    assert pacientes.count() == 6
    assert "Pacientes creados: 0." in salida.getvalue()


def test_corregir_perfiles_arregla_a_agustin_y_a_francisca():
    agustin = ProfesionalFactory(
        usuario__nombre="Agustin",
        usuario__apellido="Salina",
        especialidad="pediatrica",
        descripcion="si muchas gracias",
        titulo="tecnico en podlogia",
        institucion_titulo="DUoc",
    )
    francisca = ProfesionalFactory(
        usuario__nombre="Francisca",
        usuario__apellido="Herrera",
        descripcion="e enfoca en las uñas.",
    )
    salida = StringIO()
    call_command("corregir_perfiles", stdout=salida)
    agustin.refresh_from_db()
    francisca.refresh_from_db()
    assert agustin.especialidad == "Podología infantil"
    assert agustin.institucion_titulo == "Duoc UC" and "Podología" in agustin.titulo
    assert agustin.descripcion.startswith("Atiende a niños")
    assert francisca.descripcion == "Se enfoca en las uñas."
    # Otra vez: no cambia nada.
    salida = StringIO()
    call_command("corregir_perfiles", stdout=salida)
    assert "ya estaba bien" in salida.getvalue()


def test_favicon_y_robots():
    cliente = Client()
    favicon = cliente.get("/favicon.ico")
    assert favicon.status_code == 301 and "favicon" in favicon["Location"]
    robots = cliente.get("/robots.txt")
    assert robots.status_code == 200 and "Disallow: /paciente/" in robots.content.decode()


def test_el_inicio_del_panel_muestra_lo_que_espera_revision():
    from apps.cuentas import services as cuentas
    from apps.cuentas.models import Certificacion

    admin = UsuarioFactory(rol=Usuario.Rol.ADMIN, is_staff=True, is_superuser=True)
    cliente = Client()
    cliente.force_login(admin)
    assert "Por revisar" not in cliente.get(reverse("admin:index")).content.decode()
    podologo = ProfesionalFactory()
    cuentas.solicitar_cambio_tratamientos(profesional=podologo, tratamientos=[TratamientoFactory()])
    Certificacion.objects.create(profesional=podologo, nombre="Curso", institucion="X", anio=2020)
    html = cliente.get(reverse("admin:index")).content.decode()
    assert "Por revisar" in html
    assert "cambio de tratamientos por revisar" in html
    assert "certificación por verificar" in html
