"""Consultas de clínica. Todo dato del paciente se filtra por el usuario que pregunta.

Quién ve una ficha: el propio paciente, y el profesional que tiene o tuvo con él una cita no
cancelada. Nadie más, tampoco otro profesional de la consulta.
"""

from django.db.models import Exists, OuterRef

from apps.agenda.models import Cita
from apps.cuentas.models import Paciente, Usuario

from .models import AtencionClinica, Consentimiento, Derivacion, FichaClinica


def consentimientos_de(usuario):
    """Consentimientos del propio usuario (un paciente solo ve lo suyo)."""
    return Consentimiento.objects.filter(paciente_id=usuario.pk).order_by("-aceptado_en")


def tiene_consentimiento_vigente(paciente_id, tipo) -> bool:
    return Consentimiento.objects.filter(
        paciente_id=paciente_id, tipo=tipo, revocado_en__isnull=True
    ).exists()


def _citas_vigentes(profesional_id):
    return Cita.objects.filter(profesional_id=profesional_id).exclude(estado=Cita.Estado.CANCELADA)


def atiende_a(profesional_id, paciente_id) -> bool:
    """El profesional tiene o tuvo una cita no cancelada con el paciente."""
    return _citas_vigentes(profesional_id).filter(paciente_id=paciente_id).exists()


def pacientes_de(usuario):
    """Pacientes cuya ficha puede abrir un profesional."""
    citas = _citas_vigentes(usuario.pk).filter(paciente=OuterRef("pk"))
    return Paciente.objects.filter(Exists(citas)).select_related("usuario")


def fichas_visibles(usuario):
    if usuario.rol == Usuario.Rol.PACIENTE:
        return FichaClinica.objects.filter(paciente_id=usuario.pk)
    if usuario.rol == Usuario.Rol.PROFESIONAL:
        return FichaClinica.objects.filter(paciente__in=pacientes_de(usuario))
    return FichaClinica.objects.none()


def atenciones_visibles(usuario):
    return AtencionClinica.objects.filter(ficha__in=fichas_visibles(usuario)).select_related(
        "profesional__usuario"
    )


def derivaciones_visibles(usuario):
    return Derivacion.objects.filter(atencion__in=atenciones_visibles(usuario)).select_related(
        "atencion__profesional__usuario", "atencion__ficha__paciente__usuario"
    )


def numerar_atenciones(atenciones) -> dict:
    """Número de cada atención en la ficha ("Atención podológica N°"), por orden de fecha.

    Una corrección lleva el mismo número que la atención que corrige.
    """
    lista = list(atenciones)
    por_id = {atencion.pk: atencion for atencion in lista}

    def original(atencion):
        while atencion.corrige_id in por_id:
            atencion = por_id[atencion.corrige_id]
        return atencion

    originales = sorted((a for a in lista if a.corrige_id is None), key=lambda a: a.fecha)
    numeros = {atencion.pk: n for n, atencion in enumerate(originales, start=1)}
    return {atencion.pk: numeros.get(original(atencion).pk) for atencion in lista}
