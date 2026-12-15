"""Piezas del panel de administración."""

from django import template
from django.urls import reverse

register = template.Library()


@register.simple_tag
def pendientes_admin() -> list[dict]:
    """Lo que espera una decisión del administrador, con el enlace a la lista ya filtrada."""
    from apps.clinica.models import VersionConsentimiento
    from apps.cuentas.models import Certificacion, SolicitudCierre, SolicitudTratamientos

    cierres = SolicitudCierre.objects.filter(estado=SolicitudCierre.Estado.PENDIENTE).count()

    tratamientos = SolicitudTratamientos.objects.filter(
        estado=SolicitudTratamientos.Estado.PENDIENTE
    ).count()
    certificaciones = Certificacion.objects.filter(verificada=False).count()
    pendientes = []
    if cierres:
        pendientes.append(
            {
                "cantidad": cierres,
                "texto": "cierre de cuenta por revisar"
                if cierres == 1
                else "cierres de cuenta por revisar",
                "url": reverse("admin:cuentas_solicitudcierre_changelist")
                + "?estado__exact=pendiente",
            }
        )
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
    borrador = (
        VersionConsentimiento.objects.filter(estado=VersionConsentimiento.Estado.BORRADOR)
        .order_by("-creada_en")
        .first()
    )
    if borrador is not None:
        pendientes.append(
            {
                "cantidad": 1,
                "texto": "versión del acta en borrador, sin publicar",
                "url": reverse("admin:clinica_versionconsentimiento_change", args=[borrador.pk]),
            }
        )
    return pendientes
