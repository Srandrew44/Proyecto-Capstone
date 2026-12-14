"""Agrega citas pasadas a cada podólogo con horario, para presentar el sitio con historia:
realizadas (con su atención en la ficha), algunas reagendadas antes de realizarse, canceladas y
en que el paciente no asistió.

Usa los pacientes ya registrados, como en una consulta real: un paciente nunca tiene dos citas a
menos de SEPARACION días (ni el mismo día con dos podólogos). Por eso la ventana hacia atrás se
calcula según cuántos pacientes hay; con --semanas se fija a mano.

Las atenciones solo se registran para pacientes que ya aceptaron el consentimiento de
tratamiento de datos (el comando nunca lo acepta por ellos); el resto recibe citas canceladas o
de inasistencia. Las citas se crean directo en la base (ya ocurrieron): no envían correos ni
pasan por Webpay. Llevan el comentario MARCA, y un podólogo que ya tiene citas con esa marca se
salta, así que se puede correr más de una vez. Con --rehacer se borra antes el historial
cargado (citas, atenciones, derivaciones y marcas del dibujo que agregaron); la auditoría es de
solo escritura y conserva lo que registró.

    docker compose run --rm -e DATABASE_URL web python manage.py cargar_historial --rehacer
"""

import math
import random
from datetime import datetime, time, timedelta

from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone

from apps.agenda import selectors as agenda
from apps.agenda.models import Cita, Tratamiento
from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import registrar
from apps.clinica.models import AtencionClinica, Consentimiento, Derivacion, MarcaPie
from apps.clinica.selectors import tiene_consentimiento_vigente
from apps.cuentas.models import Paciente

from .cargar_escenario_demo import Command as Escenario

MARCA = "Historial de presentación."
SEPARACION = timedelta(days=14)  # mínimo entre dos citas del mismo paciente
SEMANAS_MIN = 8
SEMANAS_MAX = 26
REALIZADAS = 6
REAGENDADAS = 2  # de las realizadas
CANCELADAS = 2
NO_ASISTIO = 1
HORAS = [time(h, m) for h in range(8, 20) for m in (0, 30)]
MOTIVOS_CANCELACION = [
    "No puedo asistir ese día.",
    "Me salió un compromiso de trabajo.",
    "Estoy resfriado, prefiero cambiarla.",
]


class Command(Escenario):
    help = "Agrega citas pasadas a cada podólogo, con los pacientes registrados."

    def add_arguments(self, parser):
        parser.add_argument(
            "--rehacer", action="store_true", help="Borra antes el historial ya cargado."
        )
        parser.add_argument(
            "--semanas", type=int, help="Semanas hacia atrás (por defecto, según los pacientes)."
        )

    def handle(self, *args, **opciones):
        self.azar = random.Random()
        pacientes = list(Paciente.objects.filter(usuario__is_active=True).select_related("usuario"))
        if not pacientes:
            raise CommandError("No hay pacientes registrados.")
        con_consentimiento = [
            p
            for p in pacientes
            if tiene_consentimiento_vigente(p.pk, Consentimiento.Tipo.TRATAMIENTO_DATOS)
        ]
        if not con_consentimiento:
            self.stdout.write(
                "Ningún paciente aceptó el consentimiento de tratamiento de datos: solo se "
                "crean citas canceladas y de inasistencia, sin atenciones."
            )
        with transaction.atomic():
            if opciones["rehacer"]:
                borradas = self._borrar_historial()
                self.stdout.write(f"Historial anterior borrado: {borradas} citas.")
            historial = Cita.objects.filter(comentarios_paciente=MARCA)
            profesionales = []
            for profesional in agenda.profesionales_para_reservar():
                nombre = f"{profesional.usuario.nombre} {profesional.usuario.apellido}"
                if historial.filter(profesional=profesional).exists():
                    self.stdout.write(f"  {nombre}: ya tenía su historial, no se modifica.")
                else:
                    profesionales.append(profesional)
            if not profesionales:
                self.stdout.write(self.style.SUCCESS("No hay podólogos sin historial."))
                return
            semanas = opciones["semanas"] or self._semanas(
                len(profesionales), len(pacientes), len(con_consentimiento)
            )
            self.stdout.write(
                f"{len(pacientes)} pacientes ({len(con_consentimiento)} con consentimiento), "
                f"citas en las últimas {semanas} semanas."
            )
            planes = self._planificar(profesionales, semanas, pacientes, con_consentimiento)
            self._crear(planes)
        for profesional in profesionales:
            nombre = f"{profesional.usuario.nombre} {profesional.usuario.apellido}"
            suyas = [p for p in planes if p[0] == profesional]
            hechas = sum(1 for p in suyas if p[4] == Cita.Estado.REALIZADA)
            self.stdout.write(f"  {nombre}: {len(suyas)} citas, {hechas} realizadas.")
        self.stdout.write(self.style.SUCCESS(f"Historial cargado: {len(planes)} citas."))

    # --- planificación ---

    @staticmethod
    def _semanas(profesionales, pacientes, con_consentimiento) -> int:
        """Ventana para que cada paciente quepa con SEPARACION entre citas. Las fechas salen al
        azar y no quedan apretadas, así que se deja la mitad más de lo justo."""
        por_paciente = profesionales * (REALIZADAS + CANCELADAS + NO_ASISTIO) / pacientes
        if con_consentimiento:
            por_paciente = max(por_paciente, profesionales * REALIZADAS / con_consentimiento)
        semanas = math.ceil(por_paciente * SEPARACION.days * 1.5 / 7)
        return min(SEMANAS_MAX, max(SEMANAS_MIN, semanas))

    def _planificar(self, profesionales, semanas, pacientes, con_consentimiento):
        """Primero las realizadas de todos (por turnos, para repartir a los pacientes con
        consentimiento), después las canceladas y las inasistencias."""
        self.tratamientos = list(Tratamiento.objects.filter(activo=True))
        self.citas_paciente = {}  # paciente_id -> inicios planificados
        espacios = {p.pk: self._espacios(p, semanas) for p in profesionales}
        for lista in espacios.values():
            self.azar.shuffle(lista)
        ocupados = {p.pk: [] for p in profesionales}
        rondas = [Cita.Estado.REALIZADA] * REALIZADAS if con_consentimiento else []
        rondas += [Cita.Estado.CANCELADA] * CANCELADAS + [Cita.Estado.NO_ASISTIO] * NO_ASISTIO
        planes = []
        for estado in rondas:
            candidatos = con_consentimiento if estado == Cita.Estado.REALIZADA else pacientes
            for profesional in profesionales:
                plan = self._elegir(
                    profesional, espacios[profesional.pk], ocupados[profesional.pk], candidatos
                )
                if plan:
                    planes.append((profesional, *plan, estado))
        # En orden: cada atención se registra después de la anterior del mismo paciente.
        planes.sort(key=lambda p: p[1])
        return planes

    def _espacios(self, profesional, semanas):
        """Inicios posibles en las últimas `semanas`, dentro de su horario semanal."""
        hoy = timezone.localdate()
        zona = timezone.get_current_timezone()
        tramos = list(profesional.disponibilidades.filter(activa=True))
        espacios = []
        for atras in range(1, semanas * 7 + 1):
            dia = hoy - timedelta(days=atras)
            for tramo in tramos:
                if tramo.dia_semana != dia.weekday():
                    continue
                for hora in HORAS:
                    if tramo.hora_inicio <= hora < tramo.hora_fin:
                        espacios.append((datetime.combine(dia, hora, tzinfo=zona), tramo))
        return espacios

    def _paciente_libre(self, paciente, inicio) -> bool:
        """Sin otra cita (planificada o en la base) a menos de SEPARACION."""
        planificadas = self.citas_paciente.get(paciente.pk, [])
        if any(abs(inicio - otra) < SEPARACION for otra in planificadas):
            return False
        return (
            not Cita.objects.filter(
                paciente=paciente, inicio__gt=inicio - SEPARACION, inicio__lt=inicio + SEPARACION
            )
            .exclude(estado=Cita.Estado.CANCELADA)
            .exists()
        )

    def _elegir(self, profesional, espacios, ocupados, candidatos):
        """Saca un espacio libre para el podólogo y un paciente libre en esas fechas."""
        pausa = timedelta(minutes=profesional.pausa_entre_citas_min)
        while espacios:
            inicio, tramo = espacios.pop()
            tratamiento = self.azar.choice(self.tratamientos)
            fin = inicio + timedelta(minutes=tratamiento.duracion_min)
            fin_tramo = datetime.combine(inicio.date(), tramo.hora_fin, tzinfo=inicio.tzinfo)
            if fin > fin_tramo:
                continue
            # Las canceladas también cuentan: el plan aún no sabe cuál quedará cancelada.
            if any(i < fin + pausa and f > inicio - pausa for i, f in ocupados):
                continue
            if Cita.objects.filter(
                profesional=profesional, inicio__lt=fin + pausa, fin__gt=inicio - pausa
            ).exists():
                continue
            libres = [p for p in candidatos if self._paciente_libre(p, inicio)]
            if not libres:
                continue
            paciente = self.azar.choice(libres)
            self.citas_paciente.setdefault(paciente.pk, []).append(inicio)
            ocupados.append((inicio, fin))
            return inicio, tratamiento, paciente
        return None

    # --- escritura ---

    def _crear(self, planes):
        reagendar = {}  # profesional_id -> reagendadas que quedan
        for profesional, inicio, tratamiento, paciente, estado in planes:
            cita = Cita.objects.create(
                paciente=paciente,
                profesional=profesional,
                tratamiento=tratamiento,
                inicio=inicio,
                fin=inicio + timedelta(minutes=tratamiento.duracion_min),
                estado=Cita.Estado.CONFIRMADA,
                precio=tratamiento.precio,
                comentarios_paciente=MARCA,
            )
            if estado == Cita.Estado.REALIZADA:
                if reagendar.setdefault(profesional.pk, REAGENDADAS):
                    reagendar[profesional.pk] -= 1
                    self._registrar_reagendamiento(cita)
                self._atender(cita)
            elif estado == Cita.Estado.CANCELADA:
                cita.estado = estado
                cita.cancelada_en = inicio - timedelta(days=self.azar.randint(1, 3))
                cita.motivo_cancelacion = self.azar.choice(MOTIVOS_CANCELACION)
                cita.save()
            else:
                cita.estado = estado
                cita.save()

    def _registrar_reagendamiento(self, cita):
        """Como lo deja reagendar_cita: auditoría con la hora anterior (unos días antes)."""
        anterior = cita.inicio - timedelta(days=self.azar.choice([1, 2, 3]))
        registrar(
            accion=RegistroAuditoria.Accion.REAGENDAR_CITA,
            usuario=cita.paciente.usuario,
            recurso_tipo="cita",
            recurso_id=cita.pk,
            detalle={
                "por": "paciente",
                "inicio_anterior": timezone.localtime(anterior).isoformat(),
            },
        )

    def _borrar_historial(self) -> int:
        """Borra las citas con MARCA y lo que se registró en ellas: sus atenciones (y las
        correcciones de esas atenciones), derivaciones y las marcas del dibujo que agregaron.
        Una marca que esas atenciones habían retirado vuelve a quedar vigente."""
        citas = Cita.objects.filter(comentarios_paciente=MARCA)
        ids = set(AtencionClinica.objects.filter(cita__in=citas).values_list("pk", flat=True))
        while True:
            nuevas = set(
                AtencionClinica.objects.filter(corrige__in=ids).values_list("pk", flat=True)
            )
            if nuevas <= ids:
                break
            ids |= nuevas
        MarcaPie.objects.filter(atencion_baja__in=ids).exclude(atencion_alta__in=ids).update(
            atencion_baja=None, retirada_en=None
        )
        MarcaPie.objects.filter(atencion_alta__in=ids).delete()
        Derivacion.objects.filter(atencion__in=ids).delete()
        atenciones = AtencionClinica.objects.filter(pk__in=ids)
        atenciones.update(corrige=None)
        atenciones.delete()
        return citas.delete()[1].get("agenda.Cita", 0)
