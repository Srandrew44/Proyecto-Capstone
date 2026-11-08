"""Ajustes de producción. Se cargan en otro proceso: las pruebas corren con config.settings.test."""

import json
import os
import subprocess
import sys

CLAVE_LARGA = "x" * 50
LEER_AJUSTES = """
import json
from django.conf import settings as s
print(json.dumps({
    "hosts": s.ALLOWED_HOSTS,
    "origenes": s.CSRF_TRUSTED_ORIGINS,
    "middleware": s.MIDDLEWARE,
    "estaticos": s.STORAGES["staticfiles"]["BACKEND"],
    "proxy": s.SECURE_PROXY_SSL_HEADER,
    "verificar_conexion": s.DATABASES["default"]["CONN_HEALTH_CHECKS"],
    "debug": s.DEBUG,
}))
"""


def _cargar(**entorno):
    variables = {
        **os.environ,
        "DJANGO_SETTINGS_MODULE": "config.settings.prod",
        "SECRET_KEY": CLAVE_LARGA,
        "ALLOWED_HOSTS": "",
        **entorno,
    }
    return subprocess.run(
        [sys.executable, "-c", LEER_AJUSTES], env=variables, capture_output=True, text=True
    )


def test_produccion_acepta_el_dominio_de_render_y_sirve_los_estaticos():
    resultado = _cargar(
        RENDER_EXTERNAL_HOSTNAME="mypodo.onrender.com", DETRAS_DE_PROXY_HTTPS="True"
    )
    assert resultado.returncode == 0, resultado.stderr
    ajustes = json.loads(resultado.stdout)
    assert ajustes["debug"] is False
    assert ajustes["hosts"] == ["mypodo.onrender.com"]
    assert ajustes["origenes"] == ["https://mypodo.onrender.com"]
    assert ajustes["middleware"][1] == "whitenoise.middleware.WhiteNoiseMiddleware"
    assert ajustes["estaticos"].endswith("CompressedManifestStaticFilesStorage")
    assert ajustes["proxy"] == ["HTTP_X_FORWARDED_PROTO", "https"]
    assert ajustes["verificar_conexion"] is True


def test_produccion_no_arranca_con_una_clave_debil():
    resultado = _cargar(SECRET_KEY="cambia-esta-clave-en-tu-entorno-local")
    assert resultado.returncode != 0
    assert "SECRET_KEY" in resultado.stderr
