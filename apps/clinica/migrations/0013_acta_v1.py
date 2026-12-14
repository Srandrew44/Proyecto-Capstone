"""Pasa a la base el texto v1 del acta de tratamiento de datos, el que aceptaron los
pacientes hasta ahora, como primera versión publicada. Desde aquí el administrador publica
las siguientes."""

from django.db import migrations
from django.utils import timezone

CLAUSULAS_V1 = [
    (
        "Responsable",
        "{consulta}. Los podólogos que te atienden son responsables de tu ficha clínica.",
    ),
    (
        "Para qué usamos tus datos",
        "- Gestionar tus citas en la consulta.\n"
        "- Llevar tu ficha podológica y el registro de tus atenciones.\n"
        "- Enviarte correos sobre tus citas (confirmación, cambios y recordatorios).\n"
        "- Emitir documentos clínicos, como derivaciones a otros especialistas.",
    ),
    (
        "Qué datos tratamos",
        "Identificación y contacto (nombre, RUT, fecha de nacimiento, teléfono, correo, "
        "dirección), antecedentes de salud relevantes para la podología y el registro de cada "
        "atención.",
    ),
    (
        "Quién puede verlos",
        "Solo los podólogos con los que tienes o tuviste citas. Cada acceso a tu ficha queda "
        "registrado. Los informes de gestión de la consulta no contienen datos que te "
        "identifiquen.",
    ),
    (
        "Tus derechos",
        "Puedes pedir acceso, rectificación o eliminación de tus datos y revocar este "
        "consentimiento (Ley N° 19.628). La ficha clínica ya registrada se conserva durante el "
        "plazo que exige la Ley N° 20.584.",
    ),
    (
        "Seguridad",
        "Conexión cifrada, acceso por rol, contraseñas protegidas y registro de auditoría.",
    ),
]


def crear_v1(apps, schema_editor):
    Version = apps.get_model("clinica", "VersionConsentimiento")
    Clausula = apps.get_model("clinica", "ClausulaConsentimiento")
    if Version.objects.filter(tipo="tratamiento_datos").exists():
        return
    version = Version.objects.create(
        tipo="tratamiento_datos",
        version="v1",
        motivo="Texto inicial.",
        estado="publicada",
        publicada_en=timezone.now(),
    )
    for orden, (titulo, texto) in enumerate(CLAUSULAS_V1, start=1):
        Clausula.objects.create(version=version, orden=orden, titulo=titulo, texto=texto)


def borrar(apps, schema_editor):
    apps.get_model("clinica", "VersionConsentimiento").objects.filter(
        tipo="tratamiento_datos", version="v1"
    ).delete()


class Migration(migrations.Migration):
    dependencies = [("clinica", "0012_versiones_del_acta")]

    operations = [migrations.RunPython(crear_v1, borrar)]
