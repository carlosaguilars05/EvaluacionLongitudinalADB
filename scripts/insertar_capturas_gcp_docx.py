#!/usr/bin/env python3
"""
Inyector de capturas reales de Google Cloud Platform / ubiquitous.udem.edu
en la Sección 21.3 del documento final (.docx) sin introducir ligas externas.

Uso tras completar el despliegue en la nube (Fase 7):
    python scripts/insertar_capturas_gcp_docx.py ruta/gcp_consola.png ruta/gcp_app_publica.png
"""

from __future__ import annotations

from pathlib import Path
import sys

import docx
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches

ROOT = Path(__file__).resolve().parent.parent
DOCX_PATH = ROOT / "docs" / "Proy Final Clinica Terapeutica longitudinal.docx"


def insertar_imagen_despues(parrafo, ruta_img: Path, ancho_pulgadas: float = 6.2) -> None:
    nuevo = parrafo.insert_paragraph_before("")
    # Colocar el párrafo nuevo inmediatamente después del pie de figura
    parrafo._p.addnext(nuevo._p)
    nuevo.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = nuevo.add_run()
    run.add_picture(str(ruta_img), width=Inches(ancho_pulgadas))


def main() -> int:
    if len(sys.argv) not in (3, 4):
        print(
            "Uso: python scripts/insertar_capturas_gcp_docx.py "
            "<captura_consola_gcp.png> <captura_app_publica.png> [captura_tablero_gcp.png]"
        )
        return 1

    img_consola = Path(sys.argv[1]).resolve()
    img_app = Path(sys.argv[2]).resolve()
    img_tablero = Path(sys.argv[3]).resolve() if len(sys.argv) == 4 else None
    rutas = [img_consola, img_app] + ([img_tablero] if img_tablero else [])
    for p in rutas:
        if not p.is_file():
            print(f"[ERROR] No se encontró la imagen: {p}")
            return 1

    if not DOCX_PATH.is_file():
        print(f"[ERROR] No se encontró el documento: {DOCX_PATH}")
        return 1

    doc = docx.Document(str(DOCX_PATH))
    insertadas = 0
    parrafo_fig24 = None

    for p in doc.paragraphs:
        txt = p.text.strip()
        if txt.startswith("Figura 23.") or ("Google Cloud Console" in txt and txt.startswith("Figura ")):
            p.text = (
                "Figura 23. Consola de Google Cloud Platform (Compute Engine) mostrando la instancia "
                "virtual adb685718 en ejecución (zona us-central1-a, IP externa asignada) alojando "
                "PostgreSQL 16, Gunicorn y Nginx con conectividad hacia MongoDB Atlas."
            )
            insertar_imagen_despues(p, img_consola)
            insertadas += 1
        elif txt.startswith("Figura 24.") or ("accesible públicamente" in txt and txt.startswith("Figura ")):
            p.text = (
                "Figura 24. Plataforma web en operación pública a través de Internet desde Google "
                "Compute Engine: panel principal de Administración con métricas activas de PostgreSQL, "
                "estado En línea de MongoDB Atlas y aviso clínico visible."
            )
            insertar_imagen_despues(p, img_app)
            parrafo_fig24 = p
            insertadas += 1

    if insertadas < 2:
        print(f"[ADVERTENCIA] Solo se localizaron {insertadas}/2 pies de figura en la Sección 21.3.")
        return 1

    if img_tablero and parrafo_fig24 is not None:
        # El elemento inmediatamente siguiente a parrafo_fig24 ahora es la imagen de Figura 24
        p_img_24 = parrafo_fig24._p.getnext()
        p_cap_25 = parrafo_fig24.insert_paragraph_before(
            "Figura 25. Plataforma web en operación pública desde Google Compute Engine: Tablero "
            "Ejecutivo de Indicadores con resultados del Pipeline ETL anonimizado y gráficas "
            "interactivas Highcharts renderizadas desde servidor."
        )
        p_img_24.addnext(p_cap_25._p)
        insertar_imagen_despues(p_cap_25, img_tablero)
        insertadas += 1

    doc.save(str(DOCX_PATH))
    print(f"[OK] Se incrustaron {insertadas} evidencias reales de despliegue en {DOCX_PATH}.")
    print("Siguiente paso: ejecuta .\\scripts\\empaquetar_entrega.ps1 para regenerar los archivos .zip y .tar.gz.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
