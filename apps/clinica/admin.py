from django.contrib import admin, messages
from django.core.exceptions import ValidationError
from django.shortcuts import redirect
from django.urls import reverse

from apps.auditoria.services import ip_de

from . import services
from .models import ClausulaConsentimiento, Consentimiento, VersionConsentimiento


@admin.register(Consentimiento)
class ConsentimientoAdmin(admin.ModelAdmin):
    """Solo lectura: los consentimientos los acepta y revoca el propio paciente."""

    list_display = ("paciente", "tipo", "version_texto", "aceptado_en", "revocado_en")
    list_filter = ("tipo", "version_texto")
    list_select_related = ("paciente__usuario",)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


class ClausulaInline(admin.StackedInline):
    model = ClausulaConsentimiento
    extra = 0
    fields = ("orden", "titulo", "texto")

    def _editable(self, obj):
        return obj is None or not obj.publicada

    def has_add_permission(self, request, obj=None):
        return self._editable(obj) and super().has_add_permission(request, obj)

    def has_change_permission(self, request, obj=None):
        return self._editable(obj) and super().has_change_permission(request, obj)

    def has_delete_permission(self, request, obj=None):
        return self._editable(obj) and super().has_delete_permission(request, obj)


@admin.register(VersionConsentimiento)
class VersionConsentimientoAdmin(admin.ModelAdmin):
    """Acta de consentimiento por versiones. Para cambiar una cláusula se crea una versión
    nueva (parte como copia de la vigente), se edita y se publica. Una versión publicada no
    se modifica: es el texto que aceptaron los pacientes."""

    list_display = ("version", "tipo", "estado", "motivo", "publicada_en", "aceptaciones")
    list_filter = ("tipo", "estado")

    change_form_template = "admin/clinica/versionconsentimiento/change_form.html"

    @admin.display(description="aceptada por")
    def aceptaciones(self, obj):
        if not obj.publicada:
            return "—"
        n = Consentimiento.objects.filter(tipo=obj.tipo, version_texto=obj.version).count()
        return f"{n} paciente{'s' if n != 1 else ''}"

    def get_inlines(self, request, obj):
        # Al crearla no hay cláusulas que editar: se copian de la vigente al guardar.
        return [ClausulaInline] if obj is not None else []

    def get_fields(self, request, obj=None):
        if obj is None:
            return ("tipo", "motivo")
        return ("tipo", "version", "motivo", "estado", "publicada_en", "publicada_por")

    def get_readonly_fields(self, request, obj=None):
        if obj is None:
            return ()
        if obj.publicada:
            return self.get_fields(request, obj)
        return ("tipo", "version", "estado", "publicada_en", "publicada_por")

    def has_delete_permission(self, request, obj=None):
        return (obj is None or not obj.publicada) and super().has_delete_permission(request, obj)

    def save_model(self, request, obj, form, change):
        if not change:
            obj.version = services.siguiente_version(obj.tipo)
        super().save_model(request, obj, form, change)

    def save_related(self, request, form, formsets, change):
        super().save_related(request, form, formsets, change)
        # Nueva versión sin cláusulas: parte con las de la vigente, para editar solo lo que cambia.
        version = form.instance
        if not change and not version.clausulas.exists():
            vigente = services.version_vigente(version.tipo)
            for clausula in vigente.clausulas.all() if vigente else []:
                version.clausulas.create(
                    orden=clausula.orden, titulo=clausula.titulo, texto=clausula.texto
                )

    def response_add(self, request, obj, post_url_continue=None):
        # Directo a editar las cláusulas copiadas.
        return redirect(reverse("admin:clinica_versionconsentimiento_change", args=[obj.pk]))

    def response_change(self, request, obj):
        if "_publicar" in request.POST:
            try:
                services.publicar_version(version=obj, admin=request.user, ip=ip_de(request))
            except ValidationError as exc:
                self.message_user(request, " ".join(exc.messages), messages.ERROR)
                return redirect(request.path)
            self.message_user(
                request,
                f"Versión {obj.version} publicada. Los pacientes deberán aceptarla para reservar.",
            )
            return redirect(reverse("admin:clinica_versionconsentimiento_changelist"))
        return super().response_change(request, obj)
