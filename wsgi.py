"""
Punto de entrada WSGI de producción — Sistema de Gestión Clínica (Equipo 01).

Envuelve la aplicación Flask con ProxyFix de Werkzeug para propagar de forma
segura X-Forwarded-For / X-Forwarded-Proto / X-Forwarded-Host detrás de Nginx
y registrar la IP real del cliente en la bitácora de auditoría.

Uso en Google Compute Engine / Linux con Gunicorn:
    gunicorn --workers 3 --bind 127.0.0.1:8000 --timeout 120 wsgi:application
"""

from werkzeug.middleware.proxy_fix import ProxyFix

from app import app

application = ProxyFix(app, x_for=1, x_proto=1, x_host=1)

__all__ = ["application"]
