"""Crea seis pacientes ficticios para presentar el sitio, con el consentimiento de tratamiento
de datos aceptado, para que cargar_historial tenga a quién atender sin juntar citas.

Los correos usan correodemo.cl, un dominio que no existe: nada de lo que mande el sitio le
llega a una persona real. Las contraseñas se generan al correr el comando y se muestran una
sola vez (no quedan en el código). Un paciente que ya existe, por correo o RUT, se salta.

    docker compose run --rm -e DATABASE_URL web python manage.py cargar_pacientes
"""

import secrets
import string
from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from apps.clinica import services as clinica
from apps.clinica.models import Consentimiento
from apps.cuentas import services as cuentas
from apps.cuentas.models import Paciente, Usuario
from apps.cuentas.rut import normalizar_rut

DOMINIO = "correodemo.cl"

# nombre, apellidos, RUT, nacimiento, teléfono, dirección, comuna, actividad, contacto
PACIENTES = [
    ("Rosa", "Valenzuela Pizarro", "7.654.321-6", date(1949, 3, 14), "+56 9 6123 4587",
     "Av. Pedro de Valdivia 1520, depto 32", "Providencia", "Dueña de casa jubilada",
     "+56 9 8234 1190"),
    ("Jorge", "Sepúlveda Araya", "9.876.543-3", date(1962, 7, 22), "+56 9 7345 2218",
     "Los Leones 845", "Providencia", "Taxista", "+56 9 9456 7731"),
    ("Andrea", "Muñoz Castillo", "13.457.892-0", date(1978, 11, 5), "+56 9 8456 9032",
     "Av. Irarrázaval 3410, depto 1204", "Ñuñoa", "Enfermera", "+56 9 7567 3324"),
    ("Felipe", "Soto Navarrete", "16.234.781-0", date(1986, 1, 30), "+56 9 5567 1409",
     "Av. Apoquindo 4870, depto 803", "Las Condes", "Ingeniero comercial", "+56 9 6678 2045"),
    ("Catalina", "Reyes Fuentes", "18.765.432-7", date(1994, 9, 18), "+56 9 9678 5521",
     "Santa Isabel 590, depto 1507", "Santiago", "Profesora de educación física",
     "+56 9 8789 6612"),
    ("Hernán", "Espinoza Lagos", "20.123.456-5", date(1999, 6, 9), "+56 9 4789 3376",
     "Av. Grecia 2215", "Ñuñoa", "Repartidor", "+56 9 5891 4407"),
]  # fmt: skip


def correo(nombre, apellidos) -> str:
    sin_tildes = str.maketrans("áéíóúñÁÉÍÓÚÑ", "aeiounAEIOUN")
    primero = apellidos.split()[0]
    return f"{nombre}.{primero}@{DOMINIO}".translate(sin_tildes).lower()


def clave() -> str:
    """12 caracteres: letras, cuatro dígitos y un signo. Cumple las reglas del sitio."""
    letras = "".join(secrets.choice(string.ascii_lowercase) for _ in range(6))
    digitos = "".join(secrets.choice("23456789") for _ in range(4))
    return f"{letras.capitalize()}-{digitos}{secrets.choice('!#$%')}"


class Command(BaseCommand):
    help = "Crea seis pacientes ficticios (correodemo.cl) con el consentimiento aceptado."

    def handle(self, *args, **opciones):
        creados = []
        for datos in PACIENTES:
            nombre, apellidos, rut, nacimiento, fono, direccion, comuna, actividad, contacto = datos
            email = correo(nombre, apellidos)
            if (
                Usuario.objects.filter(email=email).exists()
                or Paciente.objects.filter(rut=normalizar_rut(rut)).exists()
            ):
                self.stdout.write(f"  {nombre} {apellidos}: ya existía, no se modifica.")
                continue
            password = clave()
            with transaction.atomic():
                paciente = cuentas.registrar_paciente(
                    email=email,
                    password=password,
                    nombre=nombre,
                    apellido=apellidos,
                    rut=rut,
                    fecha_nacimiento=nacimiento,
                    direccion=direccion,
                    comuna=comuna,
                    telefono=fono,
                    actividad=actividad,
                    telefono_contacto=contacto,
                )
                clinica.aceptar_consentimiento(
                    paciente=paciente, tipo=Consentimiento.Tipo.TRATAMIENTO_DATOS
                )
            creados.append((f"{nombre} {apellidos}", email, password))
        if creados:
            self.stdout.write("Guarda estas contraseñas: no se vuelven a mostrar.")
            for nombre, email, password in creados:
                self.stdout.write(f"  {nombre:<26} {email:<34} {password}")
        self.stdout.write(self.style.SUCCESS(f"Pacientes creados: {len(creados)}."))
