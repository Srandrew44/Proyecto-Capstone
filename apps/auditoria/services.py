"""Escritura del registro de auditoría. Es la capa más baja: no depende de otras apps."""

from .models import RegistroAuditoria


def ip_de(request) -> str | None:
    """IP de origen. Usa REMOTE_ADDR a propósito: X-Forwarded-For lo puede falsear el cliente.

    Si más adelante hay un proxy de confianza delante, se resuelve en el servidor, no aquí.
    """
    return request.META.get("REMOTE_ADDR") or None


def registrar(
    *,
    accion,
    usuario=None,
    recurso_tipo="",
    recurso_id=None,
    ip=None,
    detalle=None,
) -> RegistroAuditoria:
    """Agrega un registro. ``detalle`` no debe incluir datos clínicos ni credenciales."""
    if usuario is not None and not getattr(usuario, "is_authenticated", False):
        usuario = None
    return RegistroAuditoria.objects.create(
        usuario=usuario,
        accion=accion,
        recurso_tipo=recurso_tipo,
        recurso_id=recurso_id,
        ip=ip,
        detalle=detalle or {},
    )
