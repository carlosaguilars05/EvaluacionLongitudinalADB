"""
Utilidad de exportación de reportes descargables en CSV, Excel (.xlsx) y PDF.
Sistema de Gestión Clínica (Equipo 01) — Fase 6.

No ejecuta SQL ni accede a BD: recibe exclusivamente las columnas y filas ya
obtenidas por Flask mediante Stored Procedures de PostgreSQL.
"""

from __future__ import annotations

import csv
from datetime import datetime
from decimal import Decimal
import io
from typing import Any, List, Sequence

from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from reportlab.lib import colors
from reportlab.lib.pagesizes import landscape, letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def _normalizar_celda(valor: Any) -> Any:
    if valor is None:
        return ""
    if isinstance(valor, Decimal):
        return float(valor)
    if isinstance(valor, datetime):
        return valor.strftime("%Y-%m-%d %H:%M")
    return valor


def generar_csv_bytes(columnas: Sequence[str], filas: Sequence[Sequence[Any]]) -> bytes:
    """Genera un CSV codificado en UTF-8 con BOM para correcta apertura en Excel."""
    buffer = io.StringIO()
    writer = csv.writer(buffer)
    writer.writerow(list(columnas))
    for fila in filas:
        writer.writerow([_normalizar_celda(v) for v in fila])
    return buffer.getvalue().encode("utf-8-sig")


def generar_excel_bytes(
    titulo: str,
    subtitulo: str,
    columnas: Sequence[str],
    filas: Sequence[Sequence[Any]],
) -> bytes:
    """Genera un libro Excel (.xlsx) con estilos corporativos de la clínica."""
    wb = Workbook()
    ws = wb.active
    ws.title = "Reporte"

    ncols = max(1, len(columnas))
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c_tit = ws.cell(row=1, column=1, value=f"Sistema de Gestión Clínica — {titulo}")
    c_tit.fill = PatternFill("solid", fgColor="1E3A8A")
    c_tit.font = Font(color="FFFFFF", bold=True, size=13)
    c_tit.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    c_sub = ws.cell(
        row=2,
        column=1,
        value=f"{subtitulo} | Generado: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
    )
    c_sub.font = Font(color="475569", italic=True, size=10)

    fill_hdr = PatternFill("solid", fgColor="2563EB")
    font_hdr = Font(color="FFFFFF", bold=True, size=10)
    for idx, col in enumerate(columnas, start=1):
        cell = ws.cell(row=4, column=idx, value=str(col))
        cell.fill = fill_hdr
        cell.font = font_hdr
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r_idx, fila in enumerate(filas, start=5):
        for c_idx, val in enumerate(fila, start=1):
            ws.cell(row=r_idx, column=c_idx, value=_normalizar_celda(val))

    for col_idx in range(1, ncols + 1):
        max_len = len(str(columnas[col_idx - 1])) if col_idx <= len(columnas) else 10
        for r_idx in range(5, 5 + len(filas)):
            v = ws.cell(row=r_idx, column=col_idx).value
            if v is not None:
                max_len = max(max_len, len(str(v)))
        letter_col = ws.cell(row=4, column=col_idx).column_letter
        ws.column_dimensions[letter_col].width = min(max_len + 4, 42)

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()


def generar_pdf_bytes(
    titulo: str,
    subtitulo: str,
    columnas: Sequence[str],
    filas: Sequence[Sequence[Any]],
) -> bytes:
    """Genera un PDF apaisado con tabla estilizada y aviso clínico obligatorio."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=landscape(letter),
        leftMargin=0.45 * inch,
        rightMargin=0.45 * inch,
        topMargin=0.5 * inch,
        bottomMargin=0.5 * inch,
    )
    styles = getSampleStyleSheet()
    estilo_titulo = ParagraphStyle(
        "ClinicaTitulo",
        parent=styles["Heading1"],
        fontSize=15,
        textColor=colors.HexColor("#1E3A8A"),
        spaceAfter=4,
    )
    estilo_sub = ParagraphStyle(
        "ClinicaSub",
        parent=styles["Normal"],
        fontSize=9,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    estilo_celda = ParagraphStyle(
        "ClinicaCelda",
        parent=styles["Normal"],
        fontSize=8,
        leading=10,
        textColor=colors.HexColor("#1E293B"),
    )
    estilo_hdr = ParagraphStyle(
        "ClinicaHdr",
        parent=styles["Normal"],
        fontSize=8.5,
        leading=10,
        textColor=colors.white,
        fontName="Helvetica-Bold",
    )
    estilo_pie = ParagraphStyle(
        "ClinicaPie",
        parent=styles["Normal"],
        fontSize=7.5,
        textColor=colors.HexColor("#64748B"),
        spaceBefore=12,
    )

    elementos: List[Any] = [
        Paragraph(f"Sistema de Gestión Clínica (Equipo 01) — {titulo}", estilo_titulo),
        Paragraph(
            f"{subtitulo}<br/>Fecha de emisión: {datetime.now().strftime('%Y-%m-%d %H:%M')}",
            estilo_sub,
        ),
    ]

    datos_tabla = [[Paragraph(str(c), estilo_hdr) for c in columnas]]
    for fila in filas:
        datos_tabla.append([Paragraph(str(_normalizar_celda(v)), estilo_celda) for v in fila])

    if len(datos_tabla) == 1:
        datos_tabla.append(
            [Paragraph("Sin registros disponibles para este reporte.", estilo_celda)]
            + [Paragraph("", estilo_celda) for _ in range(max(0, len(columnas) - 1))]
        )

    ancho_util = landscape(letter)[0] - (0.9 * inch)
    col_widths = [ancho_util / max(1, len(columnas))] * max(1, len(columnas))

    tabla = Table(datos_tabla, colWidths=col_widths, repeatRows=1)
    tabla.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("VALIGN", (0, 0), (-1, -1), "TOP"),
                ("LEFTPADDING", (0, 0), (-1, -1), 5),
                ("RIGHTPADDING", (0, 0), (-1, -1), 5),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elementos.append(tabla)
    elementos.append(Spacer(1, 0.12 * inch))
    elementos.append(
        Paragraph(
            "<b>Aviso clínico:</b> Documento generado por plataforma académica de apoyo al seguimiento terapéutico; "
            "no sustituye la atención profesional ni debe utilizarse para emergencias.",
            estilo_pie,
        )
    )

    doc.build(elementos)
    return buffer.getvalue()
