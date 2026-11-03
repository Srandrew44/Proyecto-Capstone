"""Escrituras y casos de uso de cuentas. La lógica de negocio vive aquí, no en las vistas."""

from django.contrib.auth import authenticate, login, logout
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction

from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import ip_de, registrar

from .bloqueo import esta_bloqueado, registrar_fallo
from .models import Paciente, Profesional, Usuario
from .rut import normalizar_rut


class AutenticacionFallida(Exception):
    """Credenciales inválidas o cuenta inactiva. No distingue la causa a propósito."""


class DemasiadosIntentos(Exception):
    """El correo o la IP superaron los intentos fallidos permitidos (ver bloqueo.py)."""


def registrar_paciente(
    *,
    email,
    password,
    nombre,
    apellido,
    rut,
    fecha_nacimiento,
    direccion,
    comuna,
    telefono,
    actividad,
    telefono_contacto,
    ip=None,
) -> Paciente:
    """Crea la cuenta y el perfil de un paciente. Todo o nada."""
    email = email.strip().lower()
    errores: dict[str, list[str]] = {}

    rut_normalizado = None
    try:
        rut_normalizado = normalizar_rut(rut)
    except ValidationError as exc:
        errores["rut"] = exc.messages

    try:
        validate_password(password, user=Usuario(email=email, nombre=nombre, apellido=apellido))
    except ValidationError as exc:
        errores["password"] = exc.messages

    if Usuario.objects.filter(email__iexact=email).exists():
        errores["email"] = ["Ya existe una cuenta con este correo."]
    if rut_normalizado and Paciente.objects.filter(rut=rut_normalizado).exists():
        errores["rut"] = ["Ya existe un paciente con este RUT."]

    if errores:
        raise ValidationError(errores)

    try:
        with transaction.atomic():
            usuario = Usuario.objects.create_user(
                email,
                password,
                nombre=nombre,
                apellido=apellido,
                telefono=telefono,
                rol=Usuario.Rol.PACIENTE,
            )
            paciente = Paciente.objects.create(
                usuario=usuario,
                rut=rut_normalizado,
                fecha_nacimiento=fecha_nacimiento,
                direccion=direccion,
                comuna=comuna,
                actividad=actividad,
                telefono_contacto=telefono_contacto,
            )
    except IntegrityError as exc:  # carrera entre dos registros simultáneos
        raise ValidationError("No se pudo completar el registro. Revisa correo y RUT.") from exc

    registrar(
        accion=RegistroAuditoria.Accion.REGISTRO,
        usuario=usuario,
        recurso_tipo="usuario",
        recurso_id=usuario.pk,
        ip=ip,
    )
    return paciente


def crear_profesional(
    *,
    email,
    password,
    nombre,
    apellido,
    especialidad,
    telefono="",
    numero_colegiado="",
    pausa_entre_citas_min=15,
    descripcion="",
) -> Profesional:
    """Alta de un profesional. La hace un administrador; no existe registro público."""
    with transaction.atomic():
        usuario = Usuario.objects.create_user(
            email,
            password,
            nombre=nombre,
            apellido=apellido,
            telefono=telefono,
            rol=Usuario.Rol.PROFESIONAL,
        )
        return Profesional.objects.create(
            usuario=usuario,
            especialidad=especialidad,
            numero_colegiado=numero_colegiado,
            pausa_entre_citas_min=pausa_entre_citas_min,
            descripcion=descripcion,
        )


def iniciar_sesion(request, *, email, password) -> Usuario:
    """Autentica, abre la sesión y deja constancia en la auditoría."""
    email = email.strip().lower()
    ip = ip_de(request)
    if esta_bloqueado(email=email, ip=ip):
        registrar_fallo(email=email, ip=ip, bloqueado=True)
        raise DemasiadosIntentos
    usuario = authenticate(request, username=email, password=password)
    if usuario is None:
        # El fallo ya quedó en la auditoría, sin usuario (Anexo F, sección 4.5): lo registra
        # la señal user_login_failed (backends.py), que también cubre el panel /admin/.
        raise AutenticacionFallida
    login(request, usuario)
    registrar(
        accion=RegistroAuditoria.Accion.LOGIN,
        usuario=usuario,
        recurso_tipo="usuario",
        recurso_id=usuario.pk,
        ip=ip,
    )
    return usuario


def cerrar_sesion(request) -> None:
    logout(request)
