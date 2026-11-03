"""Producción o demo expuesta: endurecimiento de seguridad.

Las opciones de HTTPS se pueden relajar por variable de entorno SOLO para una demo local
sin certificado (SECURE_HTTPS=False).
"""

from django.core.exceptions import ImproperlyConfigured

from .base import *  # noqa: F403
from .base import SECRET_KEY, env

DEBUG = False
EMAIL_BACKEND = "django.core.mail.backends.smtp.EmailBackend"

# No arranca con la clave de ejemplo ni con una corta: con ella se pueden falsificar sesiones.
if SECRET_KEY.startswith("cambia-esta-clave") or len(SECRET_KEY) < 40:
    raise ImproperlyConfigured(
        'SECRET_KEY de producción insegura. Genera una con: python -c "from '
        'django.core.management.utils import get_random_secret_key as g; print(g())"'
    )

SECURE_HTTPS = env.bool("SECURE_HTTPS", default=True)
SECURE_SSL_REDIRECT = SECURE_HTTPS
SESSION_COOKIE_SECURE = SECURE_HTTPS
CSRF_COOKIE_SECURE = SECURE_HTTPS
SECURE_HSTS_SECONDS = 31536000 if SECURE_HTTPS else 0
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"

# Detrás de un proxy que termina el HTTPS (Render, Railway, Nginx): activar SOLO si ese proxy
# siempre reescribe X-Forwarded-Proto; si no, un cliente podría fingir que usa HTTPS.
if env.bool("DETRAS_DE_PROXY_HTTPS", default=False):
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
# Orígenes desde los que se aceptan formularios con CSRF, p. ej. https://mypodo.cl
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])
