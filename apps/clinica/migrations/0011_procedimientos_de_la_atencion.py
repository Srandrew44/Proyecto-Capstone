"""Procedimientos del papel que el podólogo marca en cada atención."""

import django.contrib.postgres.fields
from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("clinica", "0010_marcas_de_la_ficha_obligatorias"),
    ]

    operations = [
        migrations.AddField(
            model_name="atencionclinica",
            name="procedimientos",
            field=django.contrib.postgres.fields.ArrayField(
                base_field=models.CharField(
                    choices=[
                        ("antisepsia_inicial", "Antisepsia inicial"),
                        ("fomentacion", "Fomentación"),
                        ("limpieza_surcos", "Limpieza de surcos"),
                        ("onicotomia", "Onicotomía"),
                        ("pulido_laminas", "Pulido de láminas"),
                        ("pulido_piel", "Pulido de piel"),
                        ("antisepsia_final", "Antisepsia final"),
                        ("masaje_podal", "Masaje podal"),
                        ("despicularizacion", "Despicularización"),
                        ("helotomia", "Helotomía"),
                        ("desbastado", "Desbastado"),
                        ("curacion_simple", "Curación simple"),
                        ("ortonixia", "Ortonixia"),
                    ],
                    max_length=30,
                ),
                blank=True,
                default=list,
                size=None,
            ),
        ),
    ]
