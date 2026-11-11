"""Escrituras y casos de uso de cuentas. La lógica de negocio vive aquí, no en las vistas."""

from django.contrib.auth import authenticate, login, logout, update_session_auth_hash
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import PermissionDenied, ValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.auditoria.models import RegistroAuditoria
from apps.auditoria.services import ip_de, registrar

from .bloqueo import esta_bloqueado, registrar_fallo
from .documentos import limpiar_documento, limpiar_foto
from .models import Certificacion, Paciente, Profesional, Usuario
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
    """Cierra la sesión y lo deja en la auditoría (antes de cerrarla, cuando aún se sabe quién)."""
    usuario = request.user
    if usuario.is_authenticated:
        registrar(
            accion=RegistroAuditoria.Accion.LOGOUT,
            usuario=usuario,
            recurso_tipo="usuario",
            recurso_id=usuario.pk,
            ip=ip_de(request),
        )
    logout(request)


# --- perfil propio (RF-027) ---
#
# Cada usuario corrige sus datos de contacto. Los de identidad (nombre, RUT, fecha de
# nacimiento, correo) y los que afectan la agenda (especialidad, registro, pausa) los cambia
# la consulta desde el panel de administración.

CAMPOS_PACIENTE_USUARIO = ("telefono",)
CAMPOS_PACIENTE = ("telefono_contacto", "direccion", "comuna", "actividad")
CAMPOS_PROFESIONAL_USUARIO = ("telefono",)
CAMPOS_PROFESIONAL = ("descripcion",)


def actualizar_perfil(*, usuario, datos: dict, ip=None) -> list[str]:
    """Guarda los campos editables del perfil propio. Devuelve los que cambiaron.

    La auditoría guarda qué campos cambiaron, no sus valores (son datos de contacto).
    """
    if hasattr(usuario, "paciente") and usuario.rol == Usuario.Rol.PACIENTE:
        perfil, propios, del_usuario = usuario.paciente, CAMPOS_PACIENTE, CAMPOS_PACIENTE_USUARIO
    elif hasattr(usuario, "profesional") and usuario.rol == Usuario.Rol.PROFESIONAL:
        perfil = usuario.profesional
        propios, del_usuario = CAMPOS_PROFESIONAL, CAMPOS_PROFESIONAL_USUARIO
    else:
        raise ValidationError("Esta cuenta no tiene un perfil editable.")

    cambiados = []
    for objeto, campos in ((usuario, del_usuario), (perfil, propios)):
        for campo in campos:
            if campo not in datos:
                continue
            valor = datos[campo].strip()
            if getattr(objeto, campo) != valor:
                setattr(objeto, campo, valor)
                cambiados.append(campo)
    if not cambiados:
        return []
    with transaction.atomic():
        usuario.full_clean(validate_unique=False, validate_constraints=False)
        perfil.full_clean(validate_unique=False, validate_constraints=False)
        for objeto, campos in ((usuario, del_usuario), (perfil, propios)):
            if por_guardar := [c for c in cambiados if c in campos]:
                objeto.save(update_fields=por_guardar)
        registrar(
            accion=RegistroAuditoria.Accion.EDITAR_PERFIL,
            usuario=usuario,
            recurso_tipo="usuario",
            recurso_id=usuario.pk,
            ip=ip,
            detalle={"campos": cambiados},
        )
    return cambiados


def cambiar_clave(request, *, actual: str, nueva: str) -> None:
    """Cambia la contraseña propia. Exige la actual y mantiene abierta esta sesión (las demás
    sesiones de la cuenta se cierran, porque cambia el hash de la sesión)."""
    usuario = request.user
    if not usuario.check_password(actual):
        raise ValidationError({"actual": ["La contraseña actual no es correcta."]})
    if actual == nueva:
        raise ValidationError({"nueva": ["La contraseña nueva debe ser distinta de la actual."]})
    try:
        validate_password(nueva, usuario)
    except ValidationError as exc:
        raise ValidationError({"nueva": exc.messages}) from exc
    with transaction.atomic():
        usuario.set_password(nueva)
        usuario.save(update_fields=["password"])
        registrar(
            accion=RegistroAuditoria.Accion.CAMBIAR_CLAVE,
            usuario=usuario,
            recurso_tipo="usuario",
            recurso_id=usuario.pk,
            ip=ip_de(request),
        )
    update_session_auth_hash(request, usuario)


# --- perfil profesional: foto, tratamientos y certificaciones ---


def cambiar_foto(*, profesional, archivo) -> None:
    profesional.foto = limpiar_foto(archivo)
    profesional.foto_actualizada_en = timezone.now()
    profesional.save(update_fields=["foto", "foto_actualizada_en"])


def quitar_foto(*, profesional) -> None:
    # Sin fecha = sin foto: así las listas saben si hay foto sin cargar la imagen.
    profesional.foto = None
    profesional.foto_actualizada_en = None
    profesional.save(update_fields=["foto", "foto_actualizada_en"])


def cambiar_tratamientos(*, profesional, tratamientos) -> None:
    """Los tratamientos que el podólogo dice realizar (se muestran en su perfil público)."""
    profesional.tratamientos.set(tratamientos)


def agregar_certificacion(*, profesional, nombre, institucion, anio, archivo) -> Certificacion:
    """La sube el podólogo. Queda sin verificar hasta que el administrador revise el documento."""
    if not (1950 <= anio <= timezone.localdate().year):
        raise ValidationError({"anio": ["Indica un año válido."]})
    contenido, tipo = limpiar_documento(archivo)
    return Certificacion.objects.create(
        profesional=profesional,
        nombre=nombre.strip(),
        institucion=institucion.strip(),
        anio=anio,
        documento=contenido,
        documento_tipo=tipo,
        documento_nombre=(getattr(archivo, "name", "") or "")[:150],
    )


def eliminar_certificacion(*, certificacion, usuario) -> None:
    """El podólogo quita una certificación propia (por ejemplo, si la subió con un error)."""
    if not certificacion.es_de(usuario):
        raise PermissionDenied("La certificación no es de este usuario.")
    certificacion.delete()


def verificar_certificacion(*, certificacion, admin, ip=None, verificada=True) -> None:
    """El administrador revisa el documento y la publica (o la retira) del perfil público."""
    certificacion.verificada = verificada
    certificacion.verificada_por = admin if verificada else None
    certificacion.verificada_en = timezone.now() if verificada else None
    certificacion.save(update_fields=["verificada", "verificada_por", "verificada_en"])
    registrar(
        accion=RegistroAuditoria.Accion.VERIFICAR_CERTIFICACION,
        usuario=admin,
        recurso_tipo="certificacion",
        recurso_id=certificacion.pk,
        ip=ip,
        detalle={"verificada": verificada},
    )


# --- dar de baja y reactivar (no se borra: la ficha clínica se conserva) ---


def dar_de_baja(*, usuario, admin, ip=None) -> int:
    """Desactiva la cuenta: no puede entrar ni aparece para reservar. Su historia se conserva.

    Devuelve cuántas citas futuras activas quedan (de un podólogo, hay que cancelarlas o
    reagendarlas aparte: dar de baja no avisa a nadie por sí solo).
    """
    from apps.agenda.models import Cita

    if usuario.pk == admin.pk:
        raise ValidationError("No puedes darte de baja a ti mismo.")
    with transaction.atomic():
        usuario.is_active = False
        usuario.save(update_fields=["is_active"])
        registrar(
            accion=RegistroAuditoria.Accion.DAR_DE_BAJA,
            usuario=admin,
            recurso_tipo="usuario",
            recurso_id=usuario.pk,
            ip=ip,
        )
    activos = ("pendiente_pago", "agendada", "confirmada")
    return Cita.objects.filter(
        profesional_id=usuario.pk, estado__in=activos, inicio__gt=timezone.now()
    ).count()


def reactivar(*, usuario, admin, ip=None) -> None:
    with transaction.atomic():
        usuario.is_active = True
        usuario.save(update_fields=["is_active"])
        registrar(
            accion=RegistroAuditoria.Accion.REACTIVAR,
            usuario=admin,
            recurso_tipo="usuario",
            recurso_id=usuario.pk,
            ip=ip,
        )
