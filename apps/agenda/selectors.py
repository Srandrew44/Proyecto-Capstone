"""Consultas de lectura de agenda. Todo dato se filtra por el usuario que pregunta."""

from django.conf import settings
from django.db.models import Max, Min, Q

from apps.cuentas.models import Profesional

from .models import BloqueoHorario, Cita, Disponibilidad, Notificacion, Tratamiento


def tratamientos_activos():
    """Catálogo reservable. Es público para cualquier usuario con sesión."""
    return Tratamiento.objects.filter(activo=True)


def profesionales_activos():
    """Podólogos entre los que el paciente puede elegir. Solo datos de presentación."""
    return (
        Profesional.objects.filter(usuario__is_active=True)
        .select_related("usuario")
        .defer("foto")  # la imagen se pide aparte (/podologos/<id>/foto/)
        .order_by("usuario__apellido", "usuario__nombre")
    )


def profesionales_para_reservar():
    """Los activos que tienen al menos un tramo de horario activo: con los demás no hay horas
    que ofrecer (p. ej. un podólogo recién creado que aún no configura su horario)."""
    return profesionales_activos().filter(disponibilidades__activa=True).distinct()


def tratamientos_de(profesional):
    """Lo que se le puede reservar: los tratamientos aprobados por el administrador. Un podólogo
    sin lista aprobada (recién creado, por ejemplo) ofrece todo el catálogo."""
    aprobados = tratamientos_activos().filter(profesionales=profesional)
    return aprobados if aprobados.exists() else tratamientos_activos()


def realiza(profesional, tratamiento) -> bool:
    return tratamientos_de(profesional).filter(pk=tratamiento.pk).exists()


def tiene_horario(profesional) -> bool:
    return profesional.disponibilidades.filter(activa=True).exists()


def disponibilidades_de(usuario):
    """Tramos del propio profesional: nadie ve ni toca los de otro."""
    return Disponibilidad.objects.filter(profesional_id=usuario.pk)


def citas_de(usuario):
    """Citas del propio usuario, como paciente o como profesional: nadie ve las de otro."""
    return Cita.objects.filter(
        Q(paciente_id=usuario.pk) | Q(profesional_id=usuario.pk)
    ).select_related("profesional__usuario", "tratamiento")


def datos_consulta() -> dict:
    """Consulta fija donde atienden los podólogos. Se configura por entorno.

    `ubicacion` junta dirección y comuna: mientras no haya local, basta con la comuna."""
    ubicacion = ", ".join(p for p in (settings.CONSULTA_DIRECCION, settings.CONSULTA_COMUNA) if p)
    return {
        "nombre": settings.CONSULTA_NOMBRE,
        "direccion": settings.CONSULTA_DIRECCION,
        "comuna": settings.CONSULTA_COMUNA,
        "indicaciones": settings.CONSULTA_INDICACIONES,
        "telefono": settings.CONSULTA_TELEFONO,
        "correo": settings.CONSULTA_CORREO,
        "horario": settings.CONSULTA_HORARIO or horario_atencion(),
        "ubicacion": ubicacion,
    }


def _hora(h) -> str:
    return f"{h.hour}:{h.minute:02d}"


def horario_atencion() -> str:
    """Horario de la consulta sacado de los tramos activos de los podólogos que atienden.

    Por cada día va de la primera hora de inicio a la última de término, y junta los días
    seguidos con el mismo horario: "Lunes a viernes de 9:00 a 19:00 · Sábado de 9:00 a 13:00".
    """
    dias = (
        Disponibilidad.objects.filter(activa=True, profesional__usuario__is_active=True)
        .values("dia_semana")
        .annotate(inicio=Min("hora_inicio"), fin=Max("hora_fin"))
        .order_by("dia_semana")
    )
    grupos = []  # [primer día, último día, inicio, fin]
    for d in dias:
        previo = grupos[-1] if grupos else None
        if previo and previo[1] == d["dia_semana"] - 1 and previo[2:] == [d["inicio"], d["fin"]]:
            previo[1] = d["dia_semana"]
        else:
            grupos.append([d["dia_semana"], d["dia_semana"], d["inicio"], d["fin"]])
    nombres = Disponibilidad.DiaSemana
    partes = []
    for primero, ultimo, inicio, fin in grupos:
        dia = nombres(primero).label
        if ultimo == primero + 1:
            dia += " y " + nombres(ultimo).label.lower()
        elif ultimo > primero:
            dia += " a " + nombres(ultimo).label.lower()
        partes.append(f"{dia} de {_hora(inicio)} a {_hora(fin)}")
    return " · ".join(partes)


def bloqueos_de(usuario):
    """Bloqueos del propio profesional: nadie ve ni borra los de otro."""
    return BloqueoHorario.objects.filter(profesional_id=usuario.pk)


def agenda_del_dia(usuario, fecha):
    """Citas del profesional en un día (hora local), con el paciente para abrir su ficha."""
    return (
        Cita.objects.filter(profesional_id=usuario.pk, inicio__date=fecha)
        .select_related("paciente__usuario", "tratamiento", "profesional__usuario")
        .order_by("inicio")
    )


def notificaciones_de(usuario):
    """Correos dirigidos al propio usuario, del más reciente al más antiguo."""
    return Notificacion.objects.filter(destinatario_id=usuario.pk).exclude(
        estado=Notificacion.Estado.ANULADA
    )
