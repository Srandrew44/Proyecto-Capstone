from django.contrib import admin
from django.http import JsonResponse
from django.urls import include, path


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
