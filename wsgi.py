"""
Punto de entrada WSGI de producción — Sistema de Gestión Clínica (Equipo 01).

Uso en Google Compute Engine / Linux con Gunicorn:
    gunicorn --workers 3 --bind 127.0.0.1:8000 --timeout 120 wsgi:application
"""

from app import app as application

__all__ = ["application"]
