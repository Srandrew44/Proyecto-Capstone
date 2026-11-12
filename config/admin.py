"""Panel de administración con verificación en dos pasos (código de una app de autenticación).

Quien tiene acceso al panel ve datos de todos los pacientes: además de la contraseña, se le pide
un código de 6 dígitos de una app como Google Authenticator. La primera vez se le muestra un QR
para registrar la app; desde entonces, el código en cada sesión nueva. Si alguien pierde el
teléfono: `python manage.py quitar_2fa <correo>` y vuelve a registrarla.
"""

import base64
from urllib.parse import urlencode

import qrcode
import qrcode.image.svg
from django.conf import settings
from django.contrib import admin
from django.shortcuts import redirect
from django.template.response import TemplateResponse
from django.urls import path, reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.safestring import mark_safe
from django_otp import login as otp_login
from django_otp.plugins.otp_totp.models import TOTPDevice


def _qr_svg(texto: str) -> str:
    imagen = qrcode.make(texto, image_factory=qrcode.image.svg.SvgPathImage, box_size=8)
    return imagen.to_string(encoding="unicode")


class SitioAdmin(admin.AdminSite):
    site_header = "MyPodo · Administración"
    site_title = "MyPodo"
    index_title = "Panel de administración"
    site_url = "/mi-panel/"  # "Ver el sitio" lleva al panel del rol, no a la portada

    def _falta_2fa(self, request) -> bool:
        usuario = request.user
        return (
            settings.ADMIN_EXIGE_2FA
            and usuario.is_authenticated
            and usuario.is_active
            and usuario.is_staff
            and not usuario.is_verified()
        )

    def has_permission(self, request):
        return super().has_permission(request) and not self._falta_2fa(request)

    def login(self, request, extra_context=None):
        # Con la contraseña ya puesta (aquí o en /entrar/), falta el código.
        if self._falta_2fa(request):
            destino = request.GET.get("next") or reverse("admin:index")
            return redirect(f"{reverse('admin:verificar-2fa')}?{urlencode({'next': destino})}")
        return super().login(request, extra_context)

    def get_urls(self):
        return [path("verificar/", self.verificar_2fa, name="verificar-2fa"), *super().get_urls()]

    def verificar_2fa(self, request):
        usuario = request.user
        if not (usuario.is_authenticated and usuario.is_active and usuario.is_staff):
            return redirect("admin:login")
        destino = request.POST.get("next") or request.GET.get("next") or ""
        if not url_has_allowed_host_and_scheme(
            destino, allowed_hosts={request.get_host()}, require_https=request.is_secure()
        ):
            destino = reverse("admin:index")
        if not self._falta_2fa(request):
            return redirect(destino)

        dispositivo = TOTPDevice.objects.filter(user=usuario, confirmed=True).first()
        registrar = dispositivo is None
        if registrar:
            dispositivo = TOTPDevice.objects.filter(
                user=usuario, confirmed=False
            ).first() or TOTPDevice.objects.create(
                user=usuario, name="App de autenticación", confirmed=False
            )

        error = ""
        if request.method == "POST":
            codigo = request.POST.get("codigo", "").replace(" ", "")
            # verify_token aplica su propio freno: tras cada fallo hay que esperar más.
            if codigo.isdigit() and dispositivo.verify_token(codigo):
                if registrar:
                    dispositivo.confirmed = True
                    dispositivo.save(update_fields=["confirmed"])
                otp_login(request, dispositivo)
                return redirect(destino)
            error = "El código no es correcto o ya cambió. Escribe el que muestra la app ahora."

        contexto = {
            **self.each_context(request),
            "title": "Verificación en dos pasos",
            "registrar": registrar,
            "qr": mark_safe(_qr_svg(dispositivo.config_url)) if registrar else "",  # noqa: S308
            "clave": base64.b32encode(dispositivo.bin_key).decode() if registrar else "",
            "error": error,
            "next": destino,
        }
        return TemplateResponse(
            request, "admin/verificar_2fa.html", contexto, status=400 if error else 200
        )
