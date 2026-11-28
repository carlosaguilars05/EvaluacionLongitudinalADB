"""
Pruebas del Harness arquitectónico y de salud de la aplicación — Equipo 01.
Verifica cumplimiento estricto de R1 (cero SQL en Python), R2 (100% Jinja2) y todas las métricas de rúbrica.
"""

from __future__ import annotations

from pathlib import Path
import subprocess
import sys

import app as clinica_app

ROOT = Path(__file__).resolve().parent.parent


def test_verify_harness_strict_cero_errores_y_cero_advertencias():
    """python harness/verify_harness.py --strict debe pasar con código 0 y 0 advertencias."""
    resultado = subprocess.run(
        [sys.executable, str(ROOT / "harness" / "verify_harness.py"), "--strict"],
        cwd=str(ROOT),
        capture_output=True,
        text=True,
        check=False,
    )
    salida = resultado.stdout + "\n" + resultado.stderr
    assert resultado.returncode == 0, f"verify_harness.py --strict falló:\n{salida}"
    assert "[ERROR]" not in salida
    assert "[WARN]" not in salida
    assert "Cero violaciones críticas de arquitectura" in salida
    assert "mongodb_integrado         : True" in salida
    assert "etl_implementado          : True" in salida
    assert "highcharts_integrado      : True" in salida
    assert "aviso_clinico_ui          : True" in salida
    assert "tests_pytest              : True" in salida


def test_verificar_conexion_bd_por_sp():
    """La verificación de conexión de arranque usa sp_verificar_conexion y confirma conexión activa."""
    ok, mensaje = clinica_app.verificar_conexion_bd()
    assert ok is True, f"Falló la conexión a PostgreSQL vía SP: {mensaje}"
    assert "PostgreSQL" in mensaje or "Conexión" in mensaje or "OK" in mensaje.upper()
