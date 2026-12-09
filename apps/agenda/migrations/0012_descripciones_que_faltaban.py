"""Texto de «Conocer más» para los tratamientos que agregó la migración 0011.

Solo completa los que están vacíos: no pisa un texto escrito desde el panel.
"""

from django.db import migrations

# Copia de los textos de ejemplo para conservar el estado histórico de esta migración.
DESCRIPCIONES = {
    "Ortonixia": (
        "Esta atención está pensada para quienes tienen una uña muy curvada que presiona la "
        "piel o que se encarna con frecuencia. Primero revisamos la forma de la uña y el "
        "estado de la piel, y conversamos sobre tus molestias y el calzado que usas.\n\n"
        "Si la uña es apta, colocamos sobre ella una banda o un bracket que ayuda a corregir "
        "la curvatura de forma gradual a medida que crece. El valor es por uña y el proceso "
        "suele requerir controles durante varios meses. Al terminar te explicamos cómo cuidar "
        "la corrección y qué hacer si se suelta. Si hay signos de infección, primero te "
        "orientamos sobre cómo tratarla."
    ),
    "Helotomía": (
        "Esta atención está pensada para quienes tienen callos (helomas) que duelen al caminar "
        "o al usar zapatos, en la planta, sobre los dedos o entre ellos. Primero revisamos "
        "dónde están y qué presión o roce puede estar causándolos.\n\n"
        "Luego rebajamos la dureza y retiramos con cuidado el núcleo del callo con "
        "instrumental podológico. Al terminar te orientamos sobre calzado, protección de la "
        "zona y cuidado de la piel. Si la presión se mantiene, el callo puede volver a "
        "aparecer, por lo que a veces conviene un control periódico. Si tienes diabetes o "
        "problemas de circulación, avísanos antes de comenzar."
    ),
    "Curación simple": (
        "Esta atención está pensada para quienes tienen una herida pequeña o una lesión "
        "superficial en el pie, o necesitan controlar un dedo después de un tratamiento "
        "podológico. Primero revisamos la zona y conversamos sobre cómo y cuándo comenzó.\n\n"
        "Después limpiamos la lesión y la cubrimos con un apósito adecuado. El valor es por "
        "dedo. Al terminar te explicamos cómo mantenerla limpia y protegida, y cuándo volver a "
        "control. Si tienes fiebre, pus, una zona negra o morada, o diabetes con una herida, no "
        "esperes a esta atención: acude hoy a un servicio de urgencia."
    ),
}


def completar(apps, schema_editor):
    Tratamiento = apps.get_model("agenda", "Tratamiento")
    for nombre, detalle in DESCRIPCIONES.items():
        Tratamiento.objects.filter(nombre=nombre, descripcion_detallada="").update(
            descripcion_detallada=detalle
        )


class Migration(migrations.Migration):
    dependencies = [
        ("agenda", "0011_catalogo_con_precios_de_mercado"),
    ]

    operations = [migrations.RunPython(completar, migrations.RunPython.noop)]
