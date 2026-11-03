"""Freno a quien intenta adivinar contraseñas, en la API y en el panel /admin/.

Cuenta los inicios de sesión fallidos que ya guarda la auditoría, así que no necesita caché
ni tablas nuevas y funciona igual con varios procesos. Un correo se bloquea tras
MAX_POR_CORREO fallos en VENTANA (exista o no la cuenta, para no revelar cuáles existen) y
una IP tras MAX_POR_IP. Los intentos hechos durante el bloqueo no lo alargan: así nadie
puede dejar a otra persona sin entrar indefinidamente.
"""

from datetime import timedelta

from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria

VENTANA = timedelta(minutes=15)
MAX_POR_CORREO = 5
MAX_POR_IP = 30


def normalizar_email(email) -> str:
    return str(email or "").strip().lower()[:254]


def _fallos_desde(desde):
    # has_key y no `bloqueado=True`: en SQL, NOT sobre una clave ausente da NULL y excluiría
    # todos los fallos normales.
    return RegistroAuditoria.objects.filter(
        accion=RegistroAuditoria.Accion.LOGIN_FALLIDO, fecha__gte=desde
    ).exclude(detalle__has_key="bloqueado")


def esta_bloqueado(*, email, ip) -> bool:
    from .models import Usuario  # evita una importación circular con models

    email = normalizar_email(email)
    desde = timezone.now() - VENTANA
    if email:
        # Un inicio de sesión correcto reinicia la cuenta de fallos de ese correo.
        ultimo_login = (
            Usuario.objects.filter(email__iexact=email).values_list("last_login", flat=True).first()
        )
        desde_correo = max(desde, ultimo_login) if ultimo_login else desde
        if _fallos_desde(desde_correo).filter(detalle__email=email).count() >= MAX_POR_CORREO:
            return True
    return bool(ip) and _fallos_desde(desde).filter(ip=ip).count() >= MAX_POR_IP


def registrar_fallo(*, email, ip, bloqueado=False) -> None:
    from apps.auditoria.services import registrar

    detalle = {"email": normalizar_email(email)}
    if bloqueado:
        detalle["bloqueado"] = True
    registrar(accion=RegistroAuditoria.Accion.LOGIN_FALLIDO, ip=ip, detalle=detalle)
