import time

from django.core.management.base import BaseCommand

from apps.agenda.notificaciones import enviar_pendientes


class Command(BaseCommand):
    help = "Envía los correos pendientes cuya hora llegó. Con --continuo se repite sin parar."

    def add_arguments(self, parser):
        parser.add_argument(
            "--continuo",
            action="store_true",
            help="Repite el envío cada --intervalo segundos (lo usa el servicio de Docker).",
        )
        parser.add_argument("--intervalo", type=int, default=60)

    def handle(self, *args, continuo, intervalo, **options):
        while True:
            resumen = enviar_pendientes()
            if any(resumen.values()) or not continuo:
                self.stdout.write(
                    "Enviadas: {enviadas}, reintentos: {reintentos}, fallidas: {fallidas}, "
                    "anuladas: {anuladas}".format(**resumen)
                )
            if not continuo:
                return
            time.sleep(intervalo)
