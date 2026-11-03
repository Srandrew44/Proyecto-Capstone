"""Portada, entrar, registrarse y salir."""

from django.core.exceptions import ValidationError as DjangoValidationError
from django.shortcuts import redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.views.decorators.http import require_POST

from apps.agenda import selectors as agenda
from apps.auditoria.services import ip_de
from apps.cuentas import services
from apps.cuentas.api.serializers import LoginSerializer, RegistroPacienteSerializer

from .comun import contexto_base, errores_de, inicio_de, redirigir, registro_permitido, validar

CARACTERISTICAS = [
    (
        "calendario",
        "Reserva en línea",
        "Ves solo los horarios realmente libres de cada podólogo y reservas en segundos.",
    ),
    (
        "campana",
        "Recordatorios",
        "Recibes la confirmación por correo y un recordatorio 48 horas antes de tu cita.",
    ),
    (
        "ficha",
        "Tu ficha, siempre a mano",
        "Revisa tus atenciones, indicaciones y derivaciones desde tu cuenta.",
    ),
    (
        "escudo",
        "Datos protegidos",
        "Solo tu podólogo accede a tu ficha y cada acceso queda registrado.",
    ),
]
RAZONES = [
    ("estetoscopio", "Podólogos titulados", "Atención clínica con ficha podológica completa."),
    (
        "pie",
        "Pie diabético y crónico",
        "Seguimiento de cada atención y derivación cuando hace falta.",
    ),
    ("reloj", "Puntualidad", "Agenda en línea con horarios reales y pausa entre pacientes."),
]
PASOS = [
    ("Crea tu cuenta", "Con tus datos de contacto y el consentimiento de datos."),
    ("Elige podólogo y hora", "Ves solo los horarios libres de los próximos 30 días."),
    ("Recibe tu confirmación", "Te llega por correo, y un recordatorio 2 días antes."),
]


def portada(request):
    """Página pública. Solo muestra datos de presentación de la consulta, nunca de pacientes."""
    contexto = contexto_base(
        caracteristicas=CARACTERISTICAS,
        razones=RAZONES,
        pasos=PASOS,
        tratamientos=agenda.tratamientos_activos()[:6],
        profesionales=agenda.profesionales_activos()[:4],
    )
    return render(request, "web/portada.html", contexto)


def mi_inicio(request):
    """Lleva a cada usuario a su panel (o a entrar, si no tiene sesión)."""
    if not request.user.is_authenticated:
        return redirect("web:entrar")
    return redirect(inicio_de(request.user))


def _destino_seguro(request) -> str:
    """Solo se vuelve a una ruta de este mismo sitio: nunca a otro (redirección abierta)."""
    siguiente = request.POST.get("next") or request.GET.get("next") or ""
    if url_has_allowed_host_and_scheme(
        siguiente, allowed_hosts={request.get_host()}, require_https=request.is_secure()
    ):
        return siguiente
    return ""


def entrar(request):
    """GET: formulario de entrar o de registro (?modo=registro). POST: cualquiera de los dos."""
    if request.user.is_authenticated:
        return redirect(inicio_de(request.user))
    modo = request.POST.get("accion") or request.GET.get("modo") or "entrar"
    modo = "registro" if modo == "registro" else "entrar"
    contexto = contexto_base(modo=modo, errores={}, valores={}, next=_destino_seguro(request))
    if request.method == "POST":
        resultado = _registrar(request) if modo == "registro" else _entrar(request)
        if not isinstance(resultado, dict):
            return resultado
        contexto.update(errores=resultado, valores=request.POST)
        return render(request, "web/entrar.html", contexto, status=400)
    return render(request, "web/entrar.html", contexto)


def _entrar(request):
    datos, errores = validar(LoginSerializer, request.POST)
    if errores:
        return {"general": ["Escribe tu correo y tu contraseña."]}
    try:
        usuario = services.iniciar_sesion(request, **datos)
    except services.AutenticacionFallida:
        # Mensaje único: no revela si el correo existe ni si la cuenta está inactiva.
        return {"general": ["Correo o contraseña incorrectos."]}
    except services.DemasiadosIntentos:
        return {"general": ["Demasiados intentos fallidos. Espera 15 minutos y vuelve a intentar."]}
    return redirect(_destino_seguro(request) or inicio_de(usuario))


def _registrar(request):
    if not registro_permitido(request):
        return {
            "general": ["Se hicieron demasiados registros desde esta conexión. Intenta más tarde."]
        }
    datos, errores = validar(RegistroPacienteSerializer, request.POST)
    if errores:
        return errores
    try:
        services.registrar_paciente(**datos, ip=ip_de(request))
    except DjangoValidationError as exc:
        return errores_de(exc)
    services.iniciar_sesion(request, email=datos["email"], password=datos["password"])
    return redirect("/paciente/consentimiento/?nuevo=1")


@require_POST
def salir(request):
    services.cerrar_sesion(request)
    return redirigir(request, reverse("web:entrar"), "Cerraste tu sesión.", "info")
