from django.contrib.admin.apps import AdminConfig


class AdminMyPodo(AdminConfig):
    """El panel /admin/ con verificación en dos pasos (config.admin.SitioAdmin)."""

    default_site = "config.admin.SitioAdmin"
