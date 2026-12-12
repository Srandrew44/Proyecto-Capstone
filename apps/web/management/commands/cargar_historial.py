"""Agrega citas de las últimas dos semanas a cada podólogo con horario, para presentar el
sitio con historia: realizadas (con su atención en la ficha), algunas reagendadas antes de
realizarse, canceladas y en que el paciente no asistió.

Usa los pacientes ya registrados. Las atenciones solo se registran para pacientes que ya
aceptaron el consentimiento de tratamiento de datos (el comando nunca lo acepta por ellos);
el resto recibe citas canceladas o de inasistencia. Las citas se crean directo en la base
(ya ocurrieron): no envían correos ni pasan por Webpay. Llevan el comentario MARCA, y un
podólogo que ya tiene citas con esa marca se salta, así que se puede correr más de una vez.

    docker compose run --rm -e DATABASE_URL web python manage.py cargar_historial
"""

import random
from datetime import datetime, time, timedelta

from django.core.management.base import CommandError
from django.db import transaction
from django.utils import timezone

from apps.agenda import selectors as agenda
from apps.agenda.models import Cita, Tratamiento
from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import registrar
from apps.clinica.models import Consentimiento
from apps.clinica.selectors import tiene_consentimiento_vigente
from apps.cuentas.models import Paciente

from .cargar_escenario_demo import Command as Escenario

MARCA = "Historial de presentación."
DIAS = 14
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
    help = "Agrega citas pasadas (2 semanas) a cada podólogo, con los pacientes registrados."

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
        self.tratamientos = list(Tratamiento.objects.filter(activo=True))
        self.ocupado_paciente = {}  # paciente_id -> lista de (inicio, fin)
        total = 0
        for profesional in agenda.profesionales_para_reservar():
            nombre = f"{profesional.usuario.nombre} {profesional.usuario.apellido}"
            if Cita.objects.filter(profesional=profesional, comentarios_paciente=MARCA).exists():
                self.stdout.write(f"  {nombre}: ya tenía su historial, no se modifica.")
                continue
            with transaction.atomic():
                hechas = self._historial(profesional, pacientes, con_consentimiento)
            total += hechas
            self.stdout.write(f"  {nombre}: {hechas} citas.")
        self.stdout.write(self.style.SUCCESS(f"Historial cargado: {total} citas."))

    def _historial(self, profesional, pacientes, con_consentimiento) -> int:
        estados = [Cita.Estado.CANCELADA] * CANCELADAS + [Cita.Estado.NO_ASISTIO] * NO_ASISTIO
        if con_consentimiento:
            estados += [Cita.Estado.REALIZADA] * REALIZADAS
        espacios = self._espacios(profesional)
        self.azar.shuffle(espacios)
        self.planificadas = []  # (inicio, fin) ya elegidos para este podólogo
        planes = []
        for estado in estados:
            candidatos = con_consentimiento if estado == Cita.Estado.REALIZADA else pacientes
            plan = self._elegir(profesional, espacios, candidatos)
            if plan:
                planes.append((*plan, estado))
        # En orden: cada atención se registra después de la anterior.
        planes.sort(key=lambda p: p[0])
        reagendar = REAGENDADAS
        for inicio, tratamiento, paciente, estado in planes:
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
                if reagendar:
                    reagendar -= 1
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
        return len(planes)

    def _espacios(self, profesional):
        """Inicios posibles en los últimos DIAS días, dentro de su horario semanal."""
        hoy = timezone.localdate()
        zona = timezone.get_current_timezone()
        tramos = list(profesional.disponibilidades.filter(activa=True))
        espacios = []
        for atras in range(1, DIAS + 1):
            dia = hoy - timedelta(days=atras)
            for tramo in tramos:
                if tramo.dia_semana != dia.weekday():
                    continue
                for hora in HORAS:
                    if tramo.hora_inicio <= hora < tramo.hora_fin:
                        espacios.append((datetime.combine(dia, hora, tzinfo=zona), tramo))
        return espacios

    def _elegir(self, profesional, espacios, candidatos):
        """Saca un espacio libre para el podólogo y un paciente libre a esa hora."""
        pausa = timedelta(minutes=profesional.pausa_entre_citas_min)
        while espacios:
            inicio, tramo = espacios.pop()
            tratamiento = self.azar.choice(self.tratamientos)
            fin = inicio + timedelta(minutes=tratamiento.duracion_min)
            fin_tramo = datetime.combine(inicio.date(), tramo.hora_fin, tzinfo=inicio.tzinfo)
            if fin > fin_tramo:
                continue
            # Las canceladas también cuentan: el plan aún no sabe cuál quedará cancelada.
            if any(i < fin + pausa and f > inicio - pausa for i, f in self.planificadas):
                continue
            if Cita.objects.filter(
                profesional=profesional, inicio__lt=fin + pausa, fin__gt=inicio - pausa
            ).exists():
                continue
            libres = [
                p
                for p in candidatos
                if not any(i < fin and f > inicio for i, f in self.ocupado_paciente.get(p.pk, []))
                and not Cita.objects.filter(paciente=p, inicio__lt=fin, fin__gt=inicio)
                .exclude(estado=Cita.Estado.CANCELADA)
                .exists()
            ]
            if not libres:
                continue
            paciente = self.azar.choice(libres)
            self.ocupado_paciente.setdefault(paciente.pk, []).append((inicio, fin))
            self.planificadas.append((inicio, fin))
            return inicio, tratamiento, paciente
        return None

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
