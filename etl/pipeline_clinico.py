#!/usr/bin/env python3
"""
Pipeline ETL de Preprocesamiento y Análisis Clínico Anonimizado.
Sistema de Gestión Clínica (Equipo 01) — Fase 6.

Etapas del Pipeline:
  1. EXTRACT (Extracción híbrida):
     - PostgreSQL: exclusivamente vía Stored Procedures (Regla R1 — cero SQL embebido).
     - MongoDB Atlas: colecciones `bitacoras_emocionales` y `cuestionarios_instrumentos`.
  2. TRANSFORM (Preprocesamiento, limpieza, anonimización y análisis):
     - Pseudonimización SHA-256 de identificadores de paciente (cero PII en salidas).
     - Imputación controlada de valores nulos y acotamiento de rangos válidos.
     - Ingeniería de características: cohorte etaria, tasa de adherencia (%),
       cumplimiento de objetivos (%), deltas emocionales longitudinales, emoción
       predominante y clasificación de nivel de riesgo clínico.
     - Análisis estadístico poblacional: promedios, medianas, mínimos/máximos y
       correlación de Pearson entre horas de sueño e intensidad emocional.
  3. LOAD (Exportación de artefactos analíticos en etl/output/):
     - dataset_clinico_anonimizado.csv
     - analisis_longitudinal_etl.xlsx (libro multi-hoja formateado)
     - resumen_etl.json (KPIs y metadatos de ejecución para el Tablero Ejecutivo)

Uso:
    python etl/pipeline_clinico.py
"""

from __future__ import annotations

from collections import Counter
import csv
from datetime import datetime, timezone
import hashlib
import json
import math
import os
from pathlib import Path
from statistics import mean, median
import sys
from typing import Any, Dict, List, Optional, Tuple

from dotenv import load_dotenv
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
import psycopg

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

load_dotenv(ROOT / ".env")

import mongo_db  # noqa: E402

OUTPUT_DIR = ROOT / "etl" / "output"
CSV_FILENAME = "dataset_clinico_anonimizado.csv"
XLSX_FILENAME = "analisis_longitudinal_etl.xlsx"
JSON_FILENAME = "resumen_etl.json"

ESTADOS_POSITIVOS = {"tranquilo", "motivado", "calma", "feliz", "alegre"}
ESTADOS_DISFORICOS = {"ansioso", "estresado", "triste", "cansado", "irritable"}


def conectar_pg():
    host = os.environ.get("DB_HOST", "localhost")
    params: Dict[str, Any] = {
        "host": host,
        "dbname": os.environ.get("DB_NAME", "BD"),
        "user": os.environ.get("DB_USER", "usuario"),
        "password": os.environ.get("DB_PASSWORD", ""),
    }
    if not host.startswith("/"):
        params["port"] = int(os.environ.get("DB_PORT", "5432"))
        params["sslmode"] = os.environ.get("DB_SSLMODE", "prefer")
    return psycopg.connect(**params)


def pseudonimizar_id(id_paciente: int) -> str:
    """Genera pseudónimo estable SHA-256 usando sal dedicada ETL_ANON_SALT (desacoplada de sesiones)."""
    salt = os.environ.get("ETL_ANON_SALT", "clinica-equipo01-salt-longitudinal-v1")
    digest = hashlib.sha256(f"{salt}:{id_paciente}".encode("utf-8")).hexdigest()[:8].upper()
    return f"PAC-{digest}"


def calcular_malestar_ajustado(estado_animo: str, intensidad: int) -> float:
    """
    Normaliza la intensidad emocional por valencia afectiva (1-10):
      - En estados disfóricos (Ansioso, Estresado, Triste, Cansado, Irritable): mayor intensidad = mayor malestar.
      - En estados positivos (Tranquilo, Motivado): alta intensidad refleja bienestar (malestar inverso acotado).
      - En Neutral: se acota a rango moderado-bajo (<= 5).
    """
    clave = (estado_animo or "").strip().lower()
    if clave in ESTADOS_DISFORICOS:
        return float(intensidad)
    if clave in ESTADOS_POSITIVOS:
        return float(min(intensidad, max(1, 11 - intensidad)))
    return float(min(5, intensidad))


def clasificar_cohorte_etaria(edad: Optional[int]) -> str:
    if edad is None or edad < 0:
        return "No registrada"
    if edad < 26:
        return "18-25 años"
    if edad <= 35:
        return "26-35 años"
    if edad <= 50:
        return "36-50 años"
    return "51+ años"


def correlacion_pearson(xs: List[float], ys: List[float]) -> Optional[float]:
    n = min(len(xs), len(ys))
    if n < 3:
        return None
    mx = mean(xs[:n])
    my = mean(ys[:n])
    num = sum((x - mx) * (y - my) for x, y in zip(xs[:n], ys[:n]))
    den_x = math.sqrt(sum((x - mx) ** 2 for x in xs[:n]))
    den_y = math.sqrt(sum((y - my) ** 2 for y in ys[:n]))
    if den_x == 0 or den_y == 0:
        return None
    return round(num / (den_x * den_y), 4)


def extraer_datos() -> Dict[str, Any]:
    """Fase 1 (Extract): consulta PostgreSQL vía SPs y colecciones de MongoDB Atlas."""
    with conectar_pg() as conn:
        with conn.cursor() as cur:
            cur.execute("CALL sp_etl_extraer_pacientes_anonimizados('c_etl_pac', NULL)")
            cur.execute("FETCH ALL FROM c_etl_pac")
            pacientes_pg = cur.fetchall()

            cur.execute("CALL sp_reporte_indicadores_anonimizados('c_etl_ind', NULL)")
            cur.execute("FETCH ALL FROM c_etl_ind")
            indicadores_pg = cur.fetchall()

            cur.execute("CALL sp_reporte_ranking_terapeutas('c_etl_rank', NULL)")
            cur.execute("FETCH ALL FROM c_etl_rank")
            ranking_pg = cur.fetchall()

    db_mongo = mongo_db.obtener_bd_mongo()
    bitacoras = list(db_mongo[mongo_db.COLECCION_BITACORAS].find({}))
    respuestas = list(
        db_mongo[mongo_db.COLECCION_CUESTIONARIOS].find({"tipo_documento": "respuesta"})
    )

    return {
        "pacientes_pg": pacientes_pg,
        "indicadores_pg": indicadores_pg,
        "ranking_pg": ranking_pg,
        "bitacoras_mongo": bitacoras,
        "respuestas_mongo": respuestas,
    }


def transformar_datos(crudos: Dict[str, Any]) -> Dict[str, Any]:
    """Fase 2 (Transform): limpieza, imputación, anonimización y análisis estadístico."""
    nulos_imputados = 0
    bitacoras_por_pac: Dict[int, List[Dict[str, Any]]] = {}
    pares_sueno: List[float] = []
    pares_intensidad: List[float] = []
    pares_malestar: List[float] = []
    conteo_emociones_global: Counter = Counter()

    for b in crudos["bitacoras_mongo"]:
        id_p = b.get("id_paciente_pg")
        if id_p is None:
            continue
        intensidad = b.get("intensidad")
        if intensidad is None:
            intensidad = 5
            nulos_imputados += 1
        energia = b.get("energia")
        if energia is None:
            energia = 5
            nulos_imputados += 1
        sueno = b.get("sueno_horas")
        if sueno is None:
            sueno = 7.0
            nulos_imputados += 1
        emocion = (b.get("estado_animo") or "").strip()
        if not emocion:
            emocion = "Neutral"
            nulos_imputados += 1

        intensidad_limpia = max(1, min(10, int(intensidad)))
        energia_limpia = max(1, min(10, int(energia)))
        sueno_limpio = max(0.0, min(24.0, float(sueno)))
        malestar_ajustado = calcular_malestar_ajustado(emocion, intensidad_limpia)
        fecha = b.get("fecha_registro")
        fecha_iso = fecha.isoformat() if isinstance(fecha, datetime) else str(fecha or "")

        registro_limpio = {
            "fecha_iso": fecha_iso,
            "intensidad": intensidad_limpia,
            "malestar": malestar_ajustado,
            "energia": energia_limpia,
            "sueno_horas": sueno_limpio,
            "estado_animo": emocion,
        }
        bitacoras_por_pac.setdefault(int(id_p), []).append(registro_limpio)
        pares_sueno.append(sueno_limpio)
        pares_intensidad.append(float(intensidad_limpia))
        pares_malestar.append(malestar_ajustado)
        conteo_emociones_global[emocion] += 1

    # Ordenar series cronológicas por paciente
    for lista in bitacoras_por_pac.values():
        lista.sort(key=lambda r: r["fecha_iso"])

    dataset_anon: List[Dict[str, Any]] = []
    adherencias: List[float] = []
    puntajes_validos: List[float] = []
    sueno_por_paciente: List[float] = []
    malestar_por_paciente: List[float] = []
    riesgo_conteo: Counter = Counter()

    for fila in crudos["pacientes_pg"]:
        (
            id_pac, edad, sexo, estatus, total_ses, ses_comp, ses_canc,
            prom_inst, obj_tot, obj_log
        ) = fila

        if not sexo:
            sexo_limpio = "No especificado"
            nulos_imputados += 1
        else:
            sexo_limpio = str(sexo).strip()

        tasa_adherencia = round((ses_comp * 100.0) / total_ses, 2) if total_ses > 0 else 0.0
        if total_ses > 0:
            adherencias.append(tasa_adherencia)

        pct_objetivos = round((obj_log * 100.0) / obj_tot, 2) if obj_tot > 0 else 0.0
        prom_escala = float(prom_inst) if prom_inst is not None else None
        if prom_escala is not None:
            puntajes_validos.append(prom_escala)

        b_lista = bitacoras_por_pac.get(int(id_pac), [])
        n_bitacoras = len(b_lista)
        prom_intensidad = round(mean([x["intensidad"] for x in b_lista]), 2) if b_lista else None
        prom_malestar = round(mean([x["malestar"] for x in b_lista]), 2) if b_lista else None
        prom_energia = round(mean([x["energia"] for x in b_lista]), 2) if b_lista else None
        prom_sueno = round(mean([x["sueno_horas"] for x in b_lista]), 2) if b_lista else None
        if prom_sueno is not None and prom_malestar is not None:
            sueno_por_paciente.append(prom_sueno)
            malestar_por_paciente.append(prom_malestar)
        delta_intensidad = (
            round(b_lista[-1]["intensidad"] - b_lista[0]["intensidad"], 2)
            if len(b_lista) >= 2
            else None
        )
        emocion_pred = (
            Counter([x["estado_animo"] for x in b_lista]).most_common(1)[0][0]
            if b_lista
            else "Sin registros"
        )

        # Clasificación de riesgo compuesto usando malestar ajustado por valencia afectiva
        if (prom_escala is not None and prom_escala >= 15.0) or (prom_malestar is not None and prom_malestar >= 8.0):
            nivel_riesgo = "Alto"
        elif (prom_escala is not None and prom_escala >= 10.0) or (prom_malestar is not None and prom_malestar >= 6.0):
            nivel_riesgo = "Moderado"
        else:
            nivel_riesgo = "Estable"
        riesgo_conteo[nivel_riesgo] += 1

        dataset_anon.append(
            {
                "paciente_anon_id": pseudonimizar_id(int(id_pac)),
                "cohorte_etaria": clasificar_cohorte_etaria(edad),
                "sexo": sexo_limpio,
                "estatus": estatus,
                "total_sesiones": int(total_ses),
                "sesiones_completadas": int(ses_comp),
                "sesiones_canceladas": int(ses_canc),
                "tasa_adherencia_pct": tasa_adherencia,
                "objetivos_totales": int(obj_tot),
                "objetivos_logrados": int(obj_log),
                "cumplimiento_objetivos_pct": pct_objetivos,
                "promedio_instrumentos": prom_escala if prom_escala is not None else "",
                "entradas_bitacora": n_bitacoras,
                "promedio_intensidad_emocional": prom_intensidad if prom_intensidad is not None else "",
                "promedio_malestar_ajustado": prom_malestar if prom_malestar is not None else "",
                "delta_intensidad_emocional": delta_intensidad if delta_intensidad is not None else "",
                "promedio_energia": prom_energia if prom_energia is not None else "",
                "promedio_sueno_horas": prom_sueno if prom_sueno is not None else "",
                "emocion_predominante": emocion_pred,
                "nivel_riesgo_compuesto": nivel_riesgo,
            }
        )

    corr_sueno_intensidad = correlacion_pearson(pares_sueno, pares_malestar)
    corr_inter_paciente = correlacion_pearson(sueno_por_paciente, malestar_por_paciente)

    resumen = {
        "fecha_ejecucion_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC"),
        "registros_extraidos": {
            "pacientes_postgresql": len(crudos["pacientes_pg"]),
            "indicadores_cohorte_pg": len(crudos["indicadores_pg"]),
            "ranking_terapeutas_pg": len(crudos["ranking_pg"]),
            "bitacoras_mongodb": len(crudos["bitacoras_mongo"]),
            "respuestas_instrumentos_mongodb": len(crudos["respuestas_mongo"]),
        },
        "preprocesamiento": {
            "nulos_imputados": nulos_imputados,
            "campos_pii_eliminados": ["nombre", "apellido_paterno", "apellido_materno", "correo", "telefono", "notas_libres"],
            "tecnica_anonimizacion": "Pseudonimización SHA-256 con sal dedicada (ETL_ANON_SALT) + agregación por cohorte etaria",
        },
        "analisis_estadistico": {
            "tasa_adherencia_promedio_pct": round(mean(adherencias), 2) if adherencias else 0.0,
            "tasa_adherencia_mediana_pct": round(median(adherencias), 2) if adherencias else 0.0,
            "promedio_global_instrumentos": round(mean(puntajes_validos), 2) if puntajes_validos else 0.0,
            "intensidad_emocional_promedio": round(mean(pares_intensidad), 2) if pares_intensidad else 0.0,
            "malestar_ajustado_promedio": round(mean(pares_malestar), 2) if pares_malestar else 0.0,
            "sueno_promedio_horas": round(mean(pares_sueno), 2) if pares_sueno else 0.0,
            "correlacion_sueno_vs_intensidad": corr_sueno_intensidad,
            "correlacion_inter_paciente_sueno_malestar": corr_inter_paciente,
            "distribucion_riesgo": dict(riesgo_conteo),
            "top_emociones_globales": [
                {"emocion": k, "conteo": v} for k, v in conteo_emociones_global.most_common(6)
            ],
        },
        "archivos_generados": [CSV_FILENAME, XLSX_FILENAME, JSON_FILENAME],
    }

    return {
        "dataset_anon": dataset_anon,
        "indicadores_pg": crudos["indicadores_pg"],
        "ranking_pg": crudos["ranking_pg"],
        "conteo_emociones": conteo_emociones_global.most_common(),
        "resumen": resumen,
    }


def _estilizar_hoja(ws, titulo: str, encabezados: List[str], filas: List[List[Any]]) -> None:
    fill_titulo = PatternFill("solid", fgColor="1E3A8A")
    fill_header = PatternFill("solid", fgColor="2563EB")
    font_blanco = Font(color="FFFFFF", bold=True, size=11)
    font_titulo = Font(color="FFFFFF", bold=True, size=13)

    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=max(1, len(encabezados)))
    c_tit = ws.cell(row=1, column=1, value=titulo)
    c_tit.fill = fill_titulo
    c_tit.font = font_titulo
    c_tit.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 26

    for col_idx, header in enumerate(encabezados, start=1):
        cell = ws.cell(row=3, column=col_idx, value=header)
        cell.fill = fill_header
        cell.font = font_blanco
        cell.alignment = Alignment(horizontal="center", vertical="center")

    for r_idx, fila in enumerate(filas, start=4):
        for c_idx, val in enumerate(fila, start=1):
            if hasattr(val, "__float__") and not isinstance(val, (int, float, bool)):
                val = float(val)
            ws.cell(row=r_idx, column=c_idx, value=val)

    for col_idx in range(1, len(encabezados) + 1):
        max_len = len(str(encabezados[col_idx - 1]))
        for r_idx in range(4, 4 + len(filas)):
            v = ws.cell(row=r_idx, column=col_idx).value
            if v is not None:
                max_len = max(max_len, len(str(v)))
        col_letter = ws.cell(row=3, column=col_idx).column_letter
        ws.column_dimensions[col_letter].width = min(max_len + 4, 42)


def cargar_salidas(transformado: Dict[str, Any]) -> Dict[str, Path]:
    """Fase 3 (Load): escribe CSV anonimizado, libro Excel multi-hoja y resumen JSON."""
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUTPUT_DIR / CSV_FILENAME
    xlsx_path = OUTPUT_DIR / XLSX_FILENAME
    json_path = OUTPUT_DIR / JSON_FILENAME

    dataset = transformado["dataset_anon"]
    resumen = transformado["resumen"]

    # 1. CSV UTF-8 con BOM (compatible directo con Excel Windows)
    if dataset:
        fieldnames = list(dataset[0].keys())
        with csv_path.open("w", encoding="utf-8-sig", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            writer.writerows(dataset)

    # 2. Libro Excel multi-hoja
    wb = Workbook()

    ws_res = wb.active
    ws_res.title = "Resumen ETL"
    est = resumen["analisis_estadistico"]
    ext = resumen["registros_extraidos"]
    pre = resumen["preprocesamiento"]
    filas_resumen = [
        ["Fecha de ejecución", resumen["fecha_ejecucion_utc"]],
        ["Pacientes extraídos (PostgreSQL SP)", ext["pacientes_postgresql"]],
        ["Bitácoras emocionales extraídas (MongoDB Atlas)", ext["bitacoras_mongodb"]],
        ["Respuestas de instrumentos (MongoDB Atlas)", ext["respuestas_instrumentos_mongodb"]],
        ["Valores nulos imputados en limpieza", pre["nulos_imputados"]],
        ["Técnica de anonimización", pre["tecnica_anonimizacion"]],
        ["Tasa de adherencia promedio (%)", est["tasa_adherencia_promedio_pct"]],
        ["Tasa de adherencia mediana (%)", est["tasa_adherencia_mediana_pct"]],
        ["Promedio global escalas psicométricas", est["promedio_global_instrumentos"]],
        ["Intensidad emocional promedio (1-10)", est["intensidad_emocional_promedio"]],
        ["Malestar ajustado por valencia (1-10)", est["malestar_ajustado_promedio"]],
        ["Horas de sueño promedio", est["sueno_promedio_horas"]],
        ["Correlación de Pearson (Sueño vs Malestar — registros)", est["correlacion_sueno_vs_intensidad"] if est["correlacion_sueno_vs_intensidad"] is not None else "N/D"],
        ["Correlación de Pearson inter-paciente (Sueño vs Malestar)", est["correlacion_inter_paciente_sueno_malestar"] if est["correlacion_inter_paciente_sueno_malestar"] is not None else "N/D"],
    ]
    _estilizar_hoja(ws_res, "Resumen Ejecutivo — Pipeline ETL Clínico (Equipo 01)", ["Indicador", "Valor"], filas_resumen)

    ws_ds = wb.create_sheet("Cohorte Anonimizada")
    if dataset:
        headers_ds = list(dataset[0].keys())
        filas_ds = [[row[h] for h in headers_ds] for row in dataset]
        _estilizar_hoja(ws_ds, "Dataset Clínico Preprocesado y Anonimizado (PG + MongoDB)", headers_ds, filas_ds)

    ws_ind = wb.create_sheet("Indicadores Cohorte")
    _estilizar_hoja(
        ws_ind,
        "Indicadores Agregados por Cohorte Etaria y Modalidad (SP Temporal)",
        ["Rango Etario", "Modalidad", "Pacientes Únicos", "Total Sesiones", "% Completadas", "Promedio Escala"],
        [list(r) for r in transformado["indicadores_pg"]],
    )

    ws_rank = wb.create_sheet("Ranking Terapeutas")
    _estilizar_hoja(
        ws_rank,
        "Ranking de Cumplimiento por Terapeuta (SP Temporal + RANK OVER)",
        ["Posición", "Terapeuta", "Cédula", "Especialidades", "Pacientes Activos", "Sesiones", "Completadas", "Canceladas", "% Cumplimiento"],
        [list(r) for r in transformado["ranking_pg"]],
    )

    ws_emo = wb.create_sheet("Emociones MongoDB")
    _estilizar_hoja(
        ws_emo,
        "Distribución Global de Estados de Ánimo (MongoDB Atlas — Anonimizado)",
        ["Estado de Ánimo", "Registros"],
        [[k, v] for k, v in transformado["conteo_emociones"]],
    )

    wb.save(xlsx_path)

    # 3. Resumen JSON
    json_path.write_text(json.dumps(resumen, ensure_ascii=False, indent=2), encoding="utf-8")

    return {"csv": csv_path, "xlsx": xlsx_path, "json": json_path}


def ejecutar_pipeline_etl() -> Tuple[Dict[str, Any], Dict[str, Path]]:
    crudos = extraer_datos()
    transformado = transformar_datos(crudos)
    salidas = cargar_salidas(transformado)
    return transformado["resumen"], salidas


def leer_ultimo_resumen_etl() -> Optional[Dict[str, Any]]:
    json_path = OUTPUT_DIR / JSON_FILENAME
    if not json_path.is_file():
        return None
    try:
        return json.loads(json_path.read_text(encoding="utf-8"))
    except Exception:
        return None


def main() -> int:
    print("=== Ejecutando Pipeline ETL Clínico (PostgreSQL SP + MongoDB Atlas) ===")
    resumen, salidas = ejecutar_pipeline_etl()
    est = resumen["analisis_estadistico"]
    print(f"Fecha UTC                : {resumen['fecha_ejecucion_utc']}")
    print(f"Registros extraídos      : {resumen['registros_extraidos']}")
    print(f"Nulos imputados          : {resumen['preprocesamiento']['nulos_imputados']}")
    print(f"Adherencia promedio      : {est['tasa_adherencia_promedio_pct']}%")
    print(f"Promedio escalas         : {est['promedio_global_instrumentos']}")
    print(f"Correlación sueño/ánimo  : {est['correlacion_sueno_vs_intensidad']}")
    print(f"Distribución riesgo      : {est['distribucion_riesgo']}")
    for tipo, ruta in salidas.items():
        print(f"  -> {tipo.upper():<4}: {ruta}")
    print("[OK] Pipeline ETL completado correctamente.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
