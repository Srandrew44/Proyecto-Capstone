"""Ajusta dos precios tras compararlos con el mercado, de acuerdo con el podólogo (09/12/2026).

Ortonixia estaba muy por debajo y el control de pie sensible, por encima. No pisa un precio que
el administrador ya haya cambiado.
"""

from django.db import migrations

# nombre: (precio anterior, precio nuevo)
AJUSTES = {
    "Ortonixia": (12000, 15000),
    "Control de pie sensible": (28000, 24000),
}


def ajustar(apps, schema_editor):
    Tratamiento = apps.get_model("agenda", "Tratamiento")
    for nombre, (anterior, nuevo) in AJUSTES.items():
        Tratamiento.objects.filter(nombre=nombre, precio=anterior).update(precio=nuevo)


class Migration(migrations.Migration):
    dependencies = [
        ("agenda", "0012_descripciones_que_faltaban"),
    ]

    operations = [migrations.RunPython(ajustar, migrations.RunPython.noop)]
