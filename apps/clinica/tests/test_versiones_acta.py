"""Versiones del acta de consentimiento: el administrador las redacta y publica; quien aceptó
una anterior debe aceptar la nueva para reservar, pero lo ya registrado sigue igual."""

import pytest
from django.core.exceptions import ValidationError
from django.test import Client
from django.urls import reverse

from apps.auditoria.models import RegistroAuditoria
from apps.clinica import selectors, services
from apps.clinica.models import Consentimiento, VersionConsentimiento
from apps.clinica.tests.factories import ConsentimientoFactory
from apps.cuentas.models import Usuario
from apps.cuentas.tests.factories import PacienteFactory, UsuarioFactory

pytestmark = pytest.mark.django_db
DATOS = Consentimiento.Tipo.TRATAMIENTO_DATOS


def _cliente(usuario):
    cliente = Client()
    cliente.force_login(usuario)
    return cliente


def _admin():
    return UsuarioFactory(rol=Usuario.Rol.ADMIN, is_staff=True, is_superuser=True)


def _publicar_v2(admin=None, motivo="Adecuación a la Ley N° 21.719"):
    borrador = services.nuevo_borrador(tipo=DATOS)
    borrador.motivo = motivo
    borrador.save()
    clausula = borrador.clausulas.get(titulo="Tus derechos")
    clausula.texto = "Acceso, rectificación, supresión, oposición y portabilidad."
    clausula.save()
    return services.publicar_version(version=borrador, admin=admin or _admin())


def test_la_migracion_deja_la_v1_publicada_con_sus_seis_clausulas():
    vigente = selectors.version_vigente(DATOS)
    assert vigente.version == "v1" and vigente.publicada
    assert vigente.clausulas.count() == 6
    lista = vigente.clausulas.get(titulo="Para qué usamos tus datos").bloques()
    assert lista[0][0] == "ul" and len(lista[0][1]) == 4
    assert vigente.clausulas.get(orden=1).bloques("MyPodo")[0] == (
        "p",
        "MyPodo. Los podólogos que te atienden son responsables de tu ficha clínica.",
    )


def test_el_borrador_copia_la_vigente_y_no_cambia_nada_hasta_publicarse():
    borrador = services.nuevo_borrador(tipo=DATOS)
    assert borrador.version == "v2" and not borrador.publicada
    assert borrador.clausulas.count() == 6
    assert selectors.version_texto_vigente(DATOS) == "v1"


def test_publicar_exige_motivo_y_clausulas():
    borrador = services.nuevo_borrador(tipo=DATOS)
    with pytest.raises(ValidationError, match="motivo"):
        services.publicar_version(version=borrador, admin=_admin())
    vacia = VersionConsentimiento.objects.create(tipo=DATOS, version="v9", motivo="x")
    with pytest.raises(ValidationError, match="cláusula"):
        services.publicar_version(version=vacia, admin=_admin())


def test_con_una_version_nueva_hay_que_aceptarla_para_reservar_pero_se_sigue_atendiendo():
    paciente = ConsentimientoFactory(version_texto="v1").paciente
    assert selectors.consentimiento_al_dia(paciente.pk, DATOS)
    _publicar_v2()
    assert not selectors.consentimiento_al_dia(paciente.pk, DATOS)
    # La ficha y las atenciones solo piden un consentimiento vigente.
    services.exigir_consentimiento(paciente, DATOS)
    with pytest.raises(services.ConsentimientoDesactualizado):
        services.exigir_consentimiento(paciente, DATOS, al_dia=True)

    nuevo, creado = services.aceptar_consentimiento(paciente=paciente, tipo=DATOS)
    assert creado and nuevo.version_texto == "v2"
    anterior = Consentimiento.objects.get(paciente=paciente, version_texto="v1")
    assert anterior.revocado_en is not None
    assert selectors.consentimiento_al_dia(paciente.pk, DATOS)
    registro = RegistroAuditoria.objects.filter(accion="aceptar_consentimiento").latest("fecha")
    assert registro.detalle == {"tipo": DATOS, "version": "v2", "reemplaza": "v1"}


def test_el_paciente_ve_el_aviso_y_acepta_la_nueva_version_en_la_pagina():
    paciente = ConsentimientoFactory(version_texto="v1").paciente
    _publicar_v2()
    cliente = _cliente(paciente.usuario)
    inicio = cliente.get(reverse("web:paciente-inicio")).content.decode()
    assert "Consentimiento por actualizar" in inicio
    pagina = cliente.get(reverse("web:paciente-consentimiento")).content.decode()
    assert "data-acta-nueva" in pagina and "Adecuación a la Ley N° 21.719" in pagina
    assert "supresión, oposición y portabilidad" in pagina
    assert "Aceptar la nueva versión" in pagina
    cliente.post(reverse("web:paciente-consentimiento"), {"leido": "si"})
    assert selectors.consentimiento_al_dia(paciente.pk, DATOS)
    assert "Consentimiento vigente" in cliente.get(reverse("web:paciente-inicio")).content.decode()


def test_un_paciente_nuevo_acepta_directamente_la_version_vigente():
    _publicar_v2()
    paciente = PacienteFactory()
    consentimiento, _ = services.aceptar_consentimiento(paciente=paciente, tipo=DATOS)
    assert consentimiento.version_texto == "v2"


def test_el_admin_crea_edita_y_publica_desde_el_panel():
    admin = _admin()
    cliente = _cliente(admin)
    respuesta = cliente.post(
        reverse("admin:clinica_versionconsentimiento_add"),
        {
            "tipo": DATOS,
            "motivo": "Ley N° 21.719",
            "clausulas-TOTAL_FORMS": "0",
            "clausulas-INITIAL_FORMS": "0",
        },
    )
    assert respuesta.status_code == 302, respuesta.content.decode()[:800]
    borrador = VersionConsentimiento.objects.get(version="v2")
    assert borrador.clausulas.count() == 6

    url = reverse("admin:clinica_versionconsentimiento_change", args=[borrador.pk])
    assert "Publicar versión v2" in cliente.get(url).content.decode()
    clausulas = list(borrador.clausulas.all())
    datos = {
        "motivo": "Ley N° 21.719",
        "clausulas-TOTAL_FORMS": str(len(clausulas)),
        "clausulas-INITIAL_FORMS": str(len(clausulas)),
        "_publicar": "1",
    }
    for i, c in enumerate(clausulas):
        texto = "Texto nuevo de derechos." if c.titulo == "Tus derechos" else c.texto
        datos |= {
            f"clausulas-{i}-id": str(c.pk),
            f"clausulas-{i}-version": str(borrador.pk),
            f"clausulas-{i}-orden": str(c.orden),
            f"clausulas-{i}-titulo": c.titulo,
            f"clausulas-{i}-texto": texto,
        }
    respuesta = cliente.post(url, datos)
    assert respuesta.status_code == 302, respuesta.content.decode()[:800]
    borrador.refresh_from_db()
    assert borrador.publicada and borrador.publicada_por == admin
    assert selectors.version_texto_vigente(DATOS) == "v2"
    assert borrador.clausulas.get(titulo="Tus derechos").texto == "Texto nuevo de derechos."
    assert RegistroAuditoria.objects.filter(accion="publicar_consentimiento").exists()
    # Publicada: ya no se edita ni se borra.
    html = cliente.get(url).content.decode()
    assert "Publicar versión" not in html and "no se puede modificar" in html
    borrar = reverse("admin:clinica_versionconsentimiento_delete", args=[borrador.pk])
    assert cliente.get(borrar).status_code == 403


def test_al_publicar_se_avisa_por_correo_a_quien_tiene_una_version_anterior():
    from apps.agenda.models import Notificacion

    antiguo = ConsentimientoFactory(version_texto="v1").paciente
    revocado = ConsentimientoFactory(version_texto="v1").paciente
    Consentimiento.objects.filter(paciente=revocado).update(revocado_en="2030-01-01T00:00Z")
    _publicar_v2()
    avisos = Notificacion.objects.filter(tipo="acta")
    assert list(avisos.values_list("destinatario", flat=True)) == [antiguo.pk]
    aviso = avisos.get()
    assert "v2" in aviso.cuerpo and "Ley N° 21.719" in aviso.cuerpo
    assert aviso.cita is None


def test_el_panel_guia_la_actualizacion_del_acta_paso_a_paso():
    admin = _admin()
    cliente = _cliente(admin)
    lista = reverse("admin:clinica_versionconsentimiento_changelist")
    html = cliente.get(lista).content.decode()
    assert "Versión vigente: <strong>v1</strong>" in html
    assert "Crear versión nueva del acta" in html

    borrador = services.nuevo_borrador()
    html = cliente.get(lista).content.decode()
    assert "Continuar el borrador v2" in html and "Borrador (sin publicar)" in html
    # Un borrador a la vez: «Añadir» lleva al que ya existe.
    respuesta = cliente.get(reverse("admin:clinica_versionconsentimiento_add"))
    url = reverse("admin:clinica_versionconsentimiento_change", args=[borrador.pk])
    assert respuesta.status_code == 302 and respuesta.url == url
    # El borrador aparece en «Por revisar» del inicio del panel.
    assert "del acta en borrador" in cliente.get(reverse("admin:index")).content.decode()

    # Guardar el borrador no lo publica.
    clausulas = list(borrador.clausulas.all())
    datos = {
        "motivo": "Ley N° 21.719",
        "clausulas-TOTAL_FORMS": str(len(clausulas)),
        "clausulas-INITIAL_FORMS": str(len(clausulas)),
        "_guardar_borrador": "1",
    }
    for i, c in enumerate(clausulas):
        datos |= {
            f"clausulas-{i}-id": str(c.pk),
            f"clausulas-{i}-version": str(borrador.pk),
            f"clausulas-{i}-orden": str(c.orden),
            f"clausulas-{i}-titulo": c.titulo,
            f"clausulas-{i}-texto": c.texto,
        }
    respuesta = cliente.post(url, datos)
    assert respuesta.status_code == 302 and respuesta.url == url
    borrador.refresh_from_db()
    assert not borrador.publicada and borrador.motivo == "Ley N° 21.719"

    services.publicar_version(version=borrador, admin=admin)
    html = cliente.get(lista).content.decode()
    assert "Versión vigente: <strong>v2</strong>" in html and "Reemplazada" in html
    v1 = VersionConsentimiento.objects.get(version="v1")
    html = cliente.get(reverse("admin:clinica_versionconsentimiento_change", args=[v1.pk]))
    assert "Crear versión nueva del acta" in html.content.decode()
