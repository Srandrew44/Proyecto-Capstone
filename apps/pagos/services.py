"""Pago de citas con Webpay Plus.

Flujo:
1. `reservar_cita` (agenda) crea la cita pendiente de pago y su `Pago` (`crear_pago`), en la
   misma transacción. La hora queda retenida hasta `vence_en`.
2. `iniciar_webpay` abre la transacción en Transbank y devuelve a dónde enviar al paciente.
3. Webpay vuelve a la URL de retorno y `procesar_retorno` confirma el pago: si se aprueba, la
   cita se confirma y sale el correo de reserva; si no, la cita se cancela y la hora se libera.
4. Si una cita pagada se cancela, `reembolsar` devuelve el dinero por la API de Transbank. Si
   Transbank falla, el pago queda "reembolso pendiente" y la tarea periódica lo reintenta.

Este módulo no importa `apps.agenda.services` (que sí lo usa a él).
"""

import logging
import secrets
from datetime import timedelta

from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import transaction
from django.utils import timezone
from django.utils.dateparse import parse_datetime

from apps.agenda import notificaciones
from apps.agenda.models import Cita
from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import registrar
from integraciones import webpay

from .models import Pago

logger = logging.getLogger(__name__)

APROBADO = "AUTHORIZED"
MAX_INTENTOS_REEMBOLSO = 5


def requiere_pago(tratamiento) -> bool:
    return settings.PAGOS_WEBPAY_ACTIVO and tratamiento.precio > 0


def crear_pago(cita, *, ahora=None) -> Pago:
    """Pago pendiente de una cita recién reservada. No llama a Transbank."""
    ahora = ahora or timezone.now()
    return Pago.objects.create(
        cita=cita,
        monto=cita.precio,
        # "MP" + 24 caracteres al azar: única y dentro de los 26 que acepta Transbank.
        orden_compra="MP" + secrets.token_hex(12),
        vence_en=ahora + timedelta(minutes=settings.PAGOS_PLAZO_MIN),
    )


def iniciar_webpay(pago: Pago, *, url_retorno: str, ahora=None) -> tuple[str, str]:
    """Abre (o reutiliza) la transacción de Webpay. Devuelve (url, token) para el formulario."""
    if pago.estado != Pago.Estado.PENDIENTE:
        raise ValidationError("Este pago ya no está pendiente.")
    if pago.vencido(ahora):
        raise ValidationError("El tiempo para pagar terminó y la hora se liberó.")
    if pago.token:
        return pago.url_webpay, pago.token
    try:
        respuesta = webpay.crear(
            orden_compra=pago.orden_compra,
            sesion=pago.cita.paciente_id.hex,
            monto=pago.monto,
            url_retorno=url_retorno,
        )
    except webpay.ErrorWebpay as exc:
        logger.warning("Webpay no abrió la transacción %s: %s", pago.orden_compra, exc)
        raise ValidationError("No pudimos conectar con Webpay. Inténtalo en un momento.") from exc
    pago.token = respuesta["token"]
    pago.url_webpay = respuesta["url"]
    pago.save(update_fields=["token", "url_webpay"])
    return pago.url_webpay, pago.token


def procesar_retorno(datos, *, ip=None, ahora=None) -> Pago | None:
    """Atiende la vuelta desde Webpay. `datos` son los parámetros GET o POST que envía.

    - Solo `token_ws`: flujo normal; se confirma el pago (commit).
    - `TBK_TOKEN` (con o sin `token_ws`): el paciente anuló el pago en el formulario.
    - Solo `TBK_ORDEN_COMPRA`: se agotó el tiempo en Webpay.
    Devuelve el pago, o None si los datos no corresponden a ninguno. Repetir la misma vuelta
    (recargar la página) no vuelve a confirmar: el pago ya no está pendiente.
    """
    ahora = ahora or timezone.now()
    token_ws, tbk_token = datos.get("token_ws"), datos.get("TBK_TOKEN")
    if tbk_token:
        filtro = {"token": tbk_token}
    elif token_ws:
        filtro = {"token": token_ws}
    elif datos.get("TBK_ORDEN_COMPRA"):
        filtro = {"orden_compra": datos["TBK_ORDEN_COMPRA"]}
    else:
        return None

    with transaction.atomic():
        pago = (
            Pago.objects.select_for_update(of=("self",))
            .select_related("cita__paciente__usuario", "cita__profesional__usuario")
            .filter(**filtro)
            .first()
        )
        if pago is None or pago.estado != Pago.Estado.PENDIENTE:
            return pago
        if tbk_token or not token_ws:
            _cerrar_sin_cobro(pago, Pago.Estado.ABANDONADO, "Pago no completado.", ahora)
            return pago
        try:
            respuesta = webpay.confirmar(token_ws)
        except webpay.ErrorWebpay as exc:
            # El commit falla, por ejemplo, si la tarjeta fue rechazada antes de autorizar.
            pago.error = str(exc)[:500]
            _cerrar_sin_cobro(pago, Pago.Estado.RECHAZADO, "Pago rechazado.", ahora)
            return pago
        _guardar_respuesta(pago, respuesta)
        aprobado = respuesta.get("status") == APROBADO and respuesta.get("response_code") == 0
        if not aprobado:
            _cerrar_sin_cobro(pago, Pago.Estado.RECHAZADO, "Pago rechazado.", ahora)
            return pago

        pago.estado = Pago.Estado.AUTORIZADO
        pago.confirmado_en = ahora
        pago.save()
        cita = Cita.objects.select_for_update().get(pk=pago.cita_id)
        registrar(
            accion=RegistroAuditoria.Accion.PAGAR_CITA,
            usuario=cita.paciente.usuario,
            recurso_tipo="cita",
            recurso_id=cita.pk,
            ip=ip,
            detalle={"orden_compra": pago.orden_compra, "monto": pago.monto},
        )
        if cita.estado == Cita.Estado.PENDIENTE_PAGO:
            cita.estado = Cita.Estado.CONFIRMADA
            cita.save(update_fields=["estado"])
            notificaciones.notificar_reserva(cita, ahora=ahora)
            return pago
        # Webpay aprobó después de que la hora se liberó (el plazo venció): se devuelve.
        pago.estado = Pago.Estado.REEMBOLSO_PENDIENTE
        pago.save(update_fields=["estado"])
    reembolsar(pago, ahora=ahora)
    pago.refresh_from_db()
    return pago


def _guardar_respuesta(pago: Pago, respuesta: dict) -> None:
    pago.codigo_respuesta = respuesta.get("response_code")
    pago.codigo_autorizacion = respuesta.get("authorization_code") or ""
    pago.tipo_pago = respuesta.get("payment_type_code") or ""
    pago.cuotas = respuesta.get("installments_number") or 0
    tarjeta = (respuesta.get("card_detail") or {}).get("card_number") or ""
    pago.tarjeta_final = tarjeta[-4:]
    fecha = respuesta.get("transaction_date")
    pago.fecha_transaccion = parse_datetime(fecha) if fecha else None


def _cerrar_sin_cobro(pago: Pago, estado, motivo: str, ahora) -> None:
    """El pago no se cobró: se cierra y la cita pendiente se cancela, liberando la hora."""
    pago.estado = estado
    pago.save()
    Cita.objects.filter(pk=pago.cita_id, estado=Cita.Estado.PENDIENTE_PAGO).update(
        estado=Cita.Estado.CANCELADA, cancelada_en=ahora, motivo_cancelacion=motivo
    )


def vencer_pendientes(*, ahora=None, profesional=None, paciente=None) -> int:
    """Cancela las citas cuyo plazo para pagar terminó y libera sus horas.

    Se llama al reservar (para la agenda y el paciente involucrados) y en la tarea periódica.
    """
    ahora = ahora or timezone.now()
    pagos = Pago.objects.filter(estado=Pago.Estado.PENDIENTE, vence_en__lte=ahora)
    if profesional is not None:
        pagos = pagos.filter(cita__profesional=profesional)
    if paciente is not None:
        pagos = pagos.filter(cita__paciente=paciente)
    total = 0
    with transaction.atomic():
        for pago in pagos.select_for_update(of=("self",), skip_locked=True):
            _cerrar_sin_cobro(pago, Pago.Estado.VENCIDO, "Pago no completado a tiempo.", ahora)
            total += 1
    return total


def marcar_reembolso(cita) -> Pago | None:
    """Dentro de la cancelación de una cita: si estaba pagada, queda por reembolsar."""
    pago = Pago.objects.select_for_update().filter(cita=cita).first()
    if pago is None or pago.estado != Pago.Estado.AUTORIZADO:
        return None
    pago.estado = Pago.Estado.REEMBOLSO_PENDIENTE
    pago.save(update_fields=["estado"])
    return pago


def reembolsar(pago: Pago, *, ahora=None) -> bool:
    """Pide a Transbank la devolución de un pago marcado para reembolso. True si se hizo.

    Se llama fuera de la transacción de la cancelación: si Transbank no responde, la cita
    igual queda cancelada y el reembolso se reintenta después.
    """
    ahora = ahora or timezone.now()
    if pago.estado != Pago.Estado.REEMBOLSO_PENDIENTE:
        return False
    try:
        respuesta = webpay.reembolsar(pago.token, pago.monto)
    except webpay.ErrorWebpay as exc:
        logger.warning("Falló el reembolso de %s: %s", pago.orden_compra, exc)
        Pago.objects.filter(pk=pago.pk).update(
            intentos_reembolso=pago.intentos_reembolso + 1, error=str(exc)[:500]
        )
        return False
    with transaction.atomic():
        pago.estado = Pago.Estado.REEMBOLSADO
        pago.reembolsado_en = ahora
        pago.tipo_reembolso = (respuesta.get("type") or "")[:10]
        pago.error = ""
        pago.save()
        registrar(
            accion=RegistroAuditoria.Accion.REEMBOLSAR_PAGO,
            usuario=None,
            recurso_tipo="cita",
            recurso_id=pago.cita_id,
            detalle={"orden_compra": pago.orden_compra, "monto": pago.monto},
        )
    return True


def reintentar_reembolsos(*, ahora=None) -> dict:
    """Tarea periódica: reintenta los reembolsos que fallaron, hasta MAX_INTENTOS_REEMBOLSO."""
    resumen = {"reembolsados": 0, "fallidos": 0}
    pendientes = Pago.objects.filter(
        estado=Pago.Estado.REEMBOLSO_PENDIENTE, intentos_reembolso__lt=MAX_INTENTOS_REEMBOLSO
    )
    for pago in pendientes:
        clave = "reembolsados" if reembolsar(pago, ahora=ahora) else "fallidos"
        resumen[clave] += 1
    return resumen
