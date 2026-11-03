from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from django.contrib.auth.forms import UserChangeForm, UserCreationForm

from .models import Paciente, Profesional, Usuario


class UsuarioCreationForm(UserCreationForm):
    """El formulario por defecto apunta a auth.User, que aquí está reemplazado."""

    class Meta:
        model = Usuario
        fields = ("email", "nombre", "apellido", "telefono", "rol")


class UsuarioChangeForm(UserChangeForm):
    class Meta:
        model = Usuario
        fields = "__all__"


@admin.register(Usuario)
class UsuarioAdmin(UserAdmin):
    form = UsuarioChangeForm
    add_form = UsuarioCreationForm
    ordering = ("email",)
    list_display = ("email", "nombre", "apellido", "rol", "is_active", "is_staff")
    list_filter = ("rol", "is_active", "is_staff")
    search_fields = ("email", "nombre", "apellido")
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Datos personales", {"fields": ("nombre", "apellido", "telefono", "rol")}),
        (
            "Permisos",
            {"fields": ("is_active", "is_staff", "is_superuser", "groups", "user_permissions")},
        ),
        ("Fechas", {"fields": ("last_login", "fecha_registro")}),
    )
    add_fieldsets = (
        (
            None,
            {
                "classes": ("wide",),
                "fields": (
                    "email",
                    "nombre",
                    "apellido",
                    "telefono",
                    "rol",
                    "password1",
                    "password2",
                ),
            },
        ),
    )


@admin.register(Paciente)
class PacienteAdmin(admin.ModelAdmin):
    list_display = ("usuario", "rut", "comuna")
    search_fields = ("usuario__email", "usuario__apellido", "rut")
    readonly_fields = ("edad",)
    raw_id_fields = ("usuario",)
    list_select_related = ("usuario",)

    def has_delete_permission(self, request, obj=None):
        # Los datos de pacientes no se borran: la cuenta se desactiva con is_active.
        return False


@admin.register(Profesional)
class ProfesionalAdmin(admin.ModelAdmin):
    list_display = ("usuario", "especialidad", "numero_colegiado", "pausa_entre_citas_min")
    raw_id_fields = ("usuario",)
    list_select_related = ("usuario",)

    def has_delete_permission(self, request, obj=None):
        return False
