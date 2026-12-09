"""Catálogo reservable con precios bajo el mercado (08/12/2026).

El podólogo pidió precios algo más bajos que los publicados por otras consultas en Chile.
Crea los tratamientos que faltan y baja dos precios de ejemplo; no pisa un precio que el
administrador ya haya cambiado ni un tratamiento que ya exista con ese nombre.
"""

from django.db import migrations

NUEVOS = [
    (
        "Ortonixia",
        "Corrección de la curvatura de la uña con banda o bracket. Valor por uña.",
        30,
        12000,
    ),
    ("Helotomía", "Retiro de helomas (callos) y desbastado de durezas.", 45, 22000),
    ("Curación simple", "Curación de una herida o lesión del pie. Valor por dedo.", 20, 7000),
]
# nombre: (precio de ejemplo anterior, precio nuevo, descripción nueva o None)
AJUSTES = {
    "Tratamiento de hongos": (
        30000,
        22000,
        "Limpieza clínica de uñas con hongos (onicomicosis) y aplicación de alta frecuencia.",
    ),
    "Control de pie sensible": (35000, 28000, None),
}


def cargar(apps, schema_editor):
    Tratamiento = apps.get_model("agenda", "Tratamiento")
    for nombre, descripcion, duracion_min, precio in NUEVOS:
        Tratamiento.objects.get_or_create(
            nombre=nombre,
            defaults={"descripcion": descripcion, "duracion_min": duracion_min, "precio": precio},
        )
    for nombre, (anterior, nuevo, descripcion) in AJUSTES.items():
        tratamiento = Tratamiento.objects.filter(nombre=nombre, precio=anterior).first()
        if tratamiento is None:
            continue
        tratamiento.precio = nuevo
        if descripcion:
            tratamiento.descripcion = descripcion
        tratamiento.save()


class Migration(migrations.Migration):
    dependencies = [
        ("agenda", "0010_descripciones_tratamientos_demo"),
    ]

    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]
