from django.contrib import admin

from .models import ConversacionChatbot, InteraccionChatbot


class _SoloLectura(admin.ModelAdmin):
    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(InteraccionChatbot)
class InteraccionChatbotAdmin(_SoloLectura):
    """Para revisar la calidad de las orientaciones. Las fotos no se muestran aquí."""

    list_display = [
        "creada_en",
        "tipo",
        "categoria_triaje",
        "requiere_derivacion",
        "con_foto",
        "implementacion",
        "latencia_ms",
    ]
    list_filter = ["tipo", "categoria_triaje", "implementacion", "con_foto"]
    exclude = ["paciente"]


@admin.register(ConversacionChatbot)
class ConversacionChatbotAdmin(_SoloLectura):
    list_display = ["id", "creada_en", "actualizada_en"]
    exclude = ["paciente"]
