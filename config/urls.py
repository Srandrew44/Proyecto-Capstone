from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path

# Textos del panel de administración (su apariencia está en templates/admin/base_site.html).
admin.site.site_header = "MyPodo · Administración"
admin.site.site_title = "MyPodo"
admin.site.index_title = "Panel de administración"
admin.site.site_url = "/mi-panel/"  # "Ver el sitio" lleva al panel del rol, no a la portada


def salud(request):
    """Comprobación simple de que la aplicación responde."""
    return JsonResponse({"estado": "ok"})


urlpatterns = [
    path("admin/", admin.site.urls),
    path("salud/", salud, name="salud"),
    path("api/", include("apps.cuentas.api.urls")),
    path("api/", include("apps.clinica.api.urls")),
    path("api/", include("apps.agenda.api.urls")),
    path("", include("apps.web.urls")),
]
