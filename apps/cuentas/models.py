import uuid

from django.conf import settings
from django.contrib.auth.models import AbstractBaseUser, BaseUserManager, PermissionsMixin
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models.functions import Lower
from django.utils import timezone

from .rut import normalizar_rut


class UsuarioManager(BaseUserManager):
    use_in_migrations = True

    def _crear(self, email, password, **extra):
        if not email:
            raise ValueError("El correo es obligatorio.")
        email = email.strip().lower()
        usuario = self.model(email=email, **extra)
        usuario.set_password(password)
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **extra):
        extra.setdefault("is_staff", False)
        extra.setdefault("is_superuser", False)
        return self._crear(email, password, **extra)

    def create_superuser(self, email, password=None, **extra):
        extra.setdefault("is_staff", True)
        extra.setdefault("is_superuser", True)
        extra.setdefault("rol", "admin")
        if not extra["is_staff"] or not extra["is_superuser"]:
            raise ValueError("Un superusuario debe tener is_staff e is_superuser en True.")
        return self._crear(email, password, **extra)


class Usuario(AbstractBaseUser, PermissionsMixin):
    """Cuenta de acceso. Los datos propios de cada rol viven en Paciente y Profesional."""

    class Rol(models.TextChoices):
        PACIENTE = "paciente", "Paciente"
        PROFESIONAL = "profesional", "Profesional"
        ADMIN = "admin", "Administrador"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    email = models.EmailField("correo", unique=True)
    nombre = models.CharField(max_length=150)
    apellido = models.CharField(max_length=150)
    telefono = models.CharField(max_length=20, blank=True, default="")
    rol = models.CharField(max_length=20, choices=Rol.choices, default=Rol.PACIENTE)
    is_active = models.BooleanField("activo", default=True)
    is_staff = models.BooleanField("acceso al panel de administración", default=False)
    fecha_registro = models.DateTimeField(default=timezone.now)

    objects = UsuarioManager()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = ["nombre", "apellido"]

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        constraints = [
            # Respaldo en la base: el correo es único sin distinguir mayúsculas.
            models.UniqueConstraint(Lower("email"), name="usuario_email_ci_unico"),
        ]

    def __str__(self):
        return self.email

    def save(self, *args, **kwargs):
        # El correo es el identificador de acceso: siempre se guarda en minúsculas.
        self.email = self.email.strip().lower()
        super().save(*args, **kwargs)


class Paciente(models.Model):
    """Perfil del paciente. Su clave primaria es la del usuario (relación uno a uno).

    Guarda los "Antecedentes personales" de la ficha podológica, que escribe el propio
    paciente al registrarse. La edad no se guarda: se calcula. Estado civil y quién deriva,
    que están en el papel, el podólogo los descartó por irrelevantes (26/10/2026).
    """

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="paciente",
    )
    rut = models.CharField(max_length=12, unique=True)  # dato sensible
    fecha_nacimiento = models.DateField()
    direccion = models.CharField(max_length=255)
    comuna = models.CharField(max_length=100)
    actividad = models.CharField(max_length=100)  # a qué se dedica (ficha podológica)
    telefono_contacto = models.CharField(max_length=20)  # familiar o contacto de emergencia

    class Meta:
        verbose_name = "paciente"
        verbose_name_plural = "pacientes"

    def __str__(self):
        return str(self.usuario)

    def save(self, *args, **kwargs):
        self.rut = normalizar_rut(self.rut)
        super().save(*args, **kwargs)

    def clean(self):
        super().clean()
        errores = {}
        if self.rut:
            try:
                self.rut = normalizar_rut(self.rut)
            except ValidationError as exc:
                errores["rut"] = exc.messages
        if self.usuario_id and self.usuario.rol != Usuario.Rol.PACIENTE:
            errores["usuario"] = "El usuario debe tener rol paciente."
        if errores:
            raise ValidationError(errores)

    def es_de(self, usuario) -> bool:
        return usuario.is_authenticated and self.usuario_id == usuario.pk

    def edad_al(self, fecha) -> int:
        """Años cumplidos en `fecha`. La edad no se guarda: se calcula al pedirla."""
        nacimiento = self.fecha_nacimiento
        ya_cumplio = (fecha.month, fecha.day) >= (nacimiento.month, nacimiento.day)
        return fecha.year - nacimiento.year - (0 if ya_cumplio else 1)

    @property
    def edad(self) -> int:
        return self.edad_al(timezone.localdate())


class Profesional(models.Model):
    """Perfil del podólogo. Su clave primaria es la del usuario (relación uno a uno)."""

    usuario = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        primary_key=True,
        on_delete=models.PROTECT,
        related_name="profesional",
    )
    especialidad = models.CharField(max_length=100)
    numero_colegiado = models.CharField(max_length=50, blank=True)
    pausa_entre_citas_min = models.PositiveSmallIntegerField(default=15)
    descripcion = models.TextField(blank=True)

    class Meta:
        verbose_name = "profesional"
        verbose_name_plural = "profesionales"

    def __str__(self):
        return str(self.usuario)

    def clean(self):
        super().clean()
        if self.usuario_id and self.usuario.rol != Usuario.Rol.PROFESIONAL:
            raise ValidationError({"usuario": "El usuario debe tener rol profesional."})
