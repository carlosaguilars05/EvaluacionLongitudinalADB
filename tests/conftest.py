"""
Configuración y fixtures compartidos de pytest — Sistema de Gestión Clínica (Equipo 01).
Todas las pruebas de escritura sobre PostgreSQL usan rollback automático para no alterar los datos semilla.
"""

from __future__ import annotations

from pathlib import Path
import sys

import pytest

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import app as clinica_app  # noqa: E402


def iniciar_sesion(client, correo: str, password: str):
    """Helper de autenticación por formulario estándar POST /login."""
    return client.post(
        "/login",
        data={"correo": correo, "password": password},
        follow_redirects=False,
    )


@pytest.fixture
def client():
    """Cliente de pruebas Flask limpio por cada test."""
    clinica_app.app.config["TESTING"] = True
    return clinica_app.app.test_client()


@pytest.fixture
def admin_client():
    """Cliente Flask autenticado como Administrador (rol 1)."""
    clinica_app.app.config["TESTING"] = True
    c = clinica_app.app.test_client()
    resp = iniciar_sesion(c, "admin@clinica.com", "12345")
    assert resp.status_code == 302
    return c


@pytest.fixture
def terapeuta_client():
    """Cliente Flask autenticado como Terapeuta (rol 2, id_terapeuta=11)."""
    clinica_app.app.config["TESTING"] = True
    c = clinica_app.app.test_client()
    resp = iniciar_sesion(c, "paola.terapeuta@clinica.com", "12345")
    assert resp.status_code == 302
    return c


@pytest.fixture
def paciente_client():
    """Cliente Flask autenticado como Paciente (rol 3, id_paciente=33)."""
    clinica_app.app.config["TESTING"] = True
    c = clinica_app.app.test_client()
    resp = iniciar_sesion(c, "carlos.paciente@clinica.com", "12345")
    assert resp.status_code == 302
    return c


@pytest.fixture
def pg_conn():
    """
    Conexión a PostgreSQL aislada con rollback garantizado al finalizar cada prueba,
    evitando modificar permanentemente la base de datos durante pruebas de SP/triggers.
    """
    conn = clinica_app.conectar()
    try:
        yield conn
    finally:
        conn.rollback()
        conn.close()
