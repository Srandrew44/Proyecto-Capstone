"""Piezas del panel de administración."""

from django import template
from django.urls import reverse

register = template.Library()


@register.simple_tag
def pendientes_admin() -> list[dict]:
    """Lo que espera una decisión del administrador, con el enlace a la lista ya filtrada."""
    from apps.cuentas.models import Certificacion, SolicitudTratamientos

    tratamientos = SolicitudTratamientos.objects.filter(
        estado=SolicitudTratamientos.Estado.PENDIENTE
    ).count()
    certificaciones = Certificacion.objects.filter(verificada=False).count()
    pendientes = []
    if tratamientos:
        pendientes.append(
            {
                "cantidad": tratamientos,
                "texto": "cambio de tratamientos por revisar"
                if tratamientos == 1
                else "cambios de tratamientos por revisar",
                "url": reverse("admin:cuentas_solicitudtratamientos_changelist")
                + "?estado__exact=pendiente",
            }
        )
    if certificaciones:
        pendientes.append(
            {
                "cantidad": certificaciones,
                "texto": "certificación por verificar"
                if certificaciones == 1
                else "certificaciones por verificar",
                "url": reverse("admin:cuentas_certificacion_changelist") + "?verificada__exact=0",
            }
        )
    return pendientes
