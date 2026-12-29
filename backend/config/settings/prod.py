"""Production settings (Render, docker compose)."""

import os

from .base import *  # noqa: F403
from .base import env_bool, env_list

DEBUG = False

ALLOWED_HOSTS = env_list("DJANGO_ALLOWED_HOSTS", "")

# Render injects the external hostname at runtime.
_render_host = os.getenv("RENDER_EXTERNAL_HOSTNAME")
if _render_host:
    ALLOWED_HOSTS.append(_render_host)

CORS_ALLOWED_ORIGINS = env_list("CORS_ALLOWED_ORIGINS", "")
CSRF_TRUSTED_ORIGINS = [
    origin for origin in env_list("CSRF_TRUSTED_ORIGINS", "") if origin
]

# --------------------------------------------------------------------------
# Security headers. TLS is terminated by the platform, so trust its header.
# --------------------------------------------------------------------------
SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")

# On by default, but switchable: inside the compose network the hop between
# nginx and gunicorn is plain HTTP, and redirecting it would loop.
SECURE_SSL_REDIRECT = env_bool("SECURE_SSL_REDIRECT", True)
SESSION_COOKIE_SECURE = env_bool("SECURE_SSL_REDIRECT", True)
CSRF_COOKIE_SECURE = env_bool("SECURE_SSL_REDIRECT", True)
SECURE_HSTS_SECONDS = 60 * 60 * 24 * 30
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_CONTENT_TYPE_NOSNIFF = True
X_FRAME_OPTIONS = "DENY"
