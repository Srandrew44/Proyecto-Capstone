from django import forms
from django.contrib import admin

from .models import BloqueoHorario, Cita, Disponibilidad, Notificacion, Tratamiento
from .services import validar_bloqueo


@admin.register(Tratamiento)
class TratamientoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "duracion_min", "precio", "activo")
    list_filter = ("activo",)
    search_fields = ("nombre",)

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(Disponibilidad)
class DisponibilidadAdmin(admin.ModelAdmin):
    list_display = ("profesional", "dia_semana", "hora_inicio", "hora_fin", "activa")
    list_filter = ("dia_semana", "activa")
    list_select_related = ("profesional__usuario",)


@admin.register(Cita)
class CitaAdmin(admin.ModelAdmin):
    """Solo lectura: las citas se crean y cambian por los servicios, que validan las reglas."""

    list_display = ("inicio", "paciente", "profesional", "tratamiento", "estado", "precio")
    list_filter = ("estado", "profesional")
    list_select_related = ("paciente__usuario", "profesional__usuario", "tratamiento")
    date_hierarchy = "inicio"
    ordering = ("-inicio",)
    search_fields = ("paciente__usuario__email", "paciente__usuario__apellido")

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class BloqueoHorarioForm(forms.ModelForm):
    class Meta:
        model = BloqueoHorario
        fields = ["profesional", "inicio", "fin", "motivo"]

    def clean(self):
        datos = super().clean()
        profesional, inicio, fin = (datos.get(c) for c in ("profesional", "inicio", "fin"))
        if profesional and inicio and fin:
            # Mismas reglas que la API: no se bloquea un horario con citas reservadas.
            validar_bloqueo(
                profesional=profesional,
                inicio=inicio,
                fin=fin,
                motivo=datos.get("motivo", ""),
            )
        return datos


@admin.register(BloqueoHorario)
class BloqueoHorarioAdmin(admin.ModelAdmin):
    form = BloqueoHorarioForm
    list_display = ("profesional", "inicio", "fin", "motivo")
    list_filter = ("profesional",)
    list_select_related = ("profesional__usuario",)
    date_hierarchy = "inicio"
    ordering = ("-inicio",)


@admin.register(Notificacion)
class NotificacionAdmin(admin.ModelAdmin):
    """Solo lectura: sirve para revisar envíos fallidos. Los correos no llevan datos clínicos."""

    list_display = ("programada_para", "tipo", "destinatario", "estado", "intentos", "enviada_en")
    list_filter = ("estado", "tipo")
    list_select_related = ("destinatario",)
    search_fields = ("destinatario__email",)
    ordering = ("-programada_para",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False
