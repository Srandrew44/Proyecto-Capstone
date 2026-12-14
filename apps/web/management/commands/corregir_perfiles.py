"""Corrige dos perfiles del sitio publicado que se ingresaron con errores en el panel: el de
Agustin Salina (especialidad, descripción, título e institución) y la primera letra de la
descripción de Francisca Herrera ("e enfoca" en vez de "Se enfoca").

Busca a cada podólogo por nombre y apellido; si no lo encuentra, lo dice y sigue. Muestra lo
que cambia. Se puede correr más de una vez: lo que ya está bien no se toca.

    docker compose run --rm -e DATABASE_URL web python manage.py corregir_perfiles
"""

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.cuentas.models import Profesional

AGUSTIN = {
    "especialidad": "Podología infantil",
    "descripcion": (
        "Atiende a niños y adolescentes: uña encarnada, uñas que crecen curvas y pequeñas "
        "heridas o ampollas por el calzado. Explica cada paso al niño y a su familia para que "
        "la atención sea tranquila, y les enseña a cortar las uñas y a elegir el calzado "
        "durante el crecimiento."
    ),
    "titulo": "Técnico de Nivel Superior en Podología",
    "institucion_titulo": "Duoc UC",
}


class Command(BaseCommand):
    help = "Corrige los perfiles de Agustin Salina y Francisca Herrera."

    def handle(self, *args, **opciones):
        with transaction.atomic():
            agustin = self._buscar(("Agustin", "Agustín"), "Salina")
            if agustin:
                self._fijar(agustin, AGUSTIN)
            francisca = self._buscar(("Francisca",), "Herrera")
            if francisca:
                descripcion = francisca.descripcion.strip()
                if descripcion.startswith("e enfoca"):
                    self._fijar(francisca, {"descripcion": "S" + descripcion})
                else:
                    self.stdout.write("  Francisca Herrera: la descripción ya estaba bien.")
        self.stdout.write(self.style.SUCCESS("Listo."))

    def _buscar(self, nombres, apellido):
        # Con o sin tilde en el nombre, y el apellido por su comienzo (Salina / Salinas).
        encontrados = Profesional.objects.filter(
            usuario__nombre__iregex=r"^(" + "|".join(nombres) + r")$",
            usuario__apellido__istartswith=apellido,
        ).select_related("usuario")
        if encontrados.count() != 1:
            estado = "no está" if not encontrados else "hay más de uno"
            self.stdout.write(f"  {nombres[0]} {apellido}: {estado}, no se modifica.")
            return None
        return encontrados.get()

    def _fijar(self, profesional, valores):
        nombre = f"{profesional.usuario.nombre} {profesional.usuario.apellido}"
        cambios = {campo: valor for campo, valor in valores.items()
                   if getattr(profesional, campo) != valor}  # fmt: skip
        if not cambios:
            self.stdout.write(f"  {nombre}: ya estaba bien.")
            return
        for campo, valor in cambios.items():
            self.stdout.write(f"  {nombre} · {campo}: «{getattr(profesional, campo)}» → «{valor}»")
            setattr(profesional, campo, valor)
        profesional.save(update_fields=list(cambios))
