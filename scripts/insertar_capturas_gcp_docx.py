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
    if len(sys.argv) != 3:
        print("Uso: python scripts/insertar_capturas_gcp_docx.py <captura_consola_gcp.png> <captura_app_publica.png>")
        return 1

    img_consola = Path(sys.argv[1]).resolve()
    img_app = Path(sys.argv[2]).resolve()
    for p in (img_consola, img_app):
        if not p.is_file():
            print(f"[ERROR] No se encontró la imagen: {p}")
            return 1

    if not DOCX_PATH.is_file():
        print(f"[ERROR] No se encontró el documento: {DOCX_PATH}")
        return 1

    doc = docx.Document(str(DOCX_PATH))
    insertadas = 0

    for p in doc.paragraphs:
        txt = p.text.strip()
        if txt.startswith("Figura 23.") or ("Google Cloud Console" in txt and txt.startswith("Figura ")):
            p.text = (
                "Figura 23. Consola de Google Cloud Platform mostrando la instancia activa de "
                "Cloud SQL for PostgreSQL y la máquina virtual de Compute Engine en ejecución."
            )
            insertar_imagen_despues(p, img_consola)
            insertadas += 1
        elif txt.startswith("Figura 24.") or ("accesible públicamente" in txt and txt.startswith("Figura ")):
            p.text = (
                "Figura 24. Plataforma web en operación pública a través de Internet en "
                "Google Compute Engine / publicación institucional UDEM con conectividad verificada."
            )
            insertar_imagen_despues(p, img_app)
            insertadas += 1

    if insertadas < 2:
        print(f"[ADVERTENCIA] Solo se localizaron {insertadas}/2 pies de figura en la Sección 21.3.")
        return 1

    doc.save(str(DOCX_PATH))
    print(f"[OK] Se incrustaron las 2 evidencias de despliegue en {DOCX_PATH}.")
    print("Siguiente paso: ejecuta .\\scripts\\empaquetar_entrega.ps1 para regenerar los archivos .zip y .tar.gz.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
