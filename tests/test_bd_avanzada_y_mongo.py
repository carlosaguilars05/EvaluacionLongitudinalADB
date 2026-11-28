"""
Pruebas de PostgreSQL Avanzado (SPs con Tablas Temporales, Vistas vw_*, Triggers,
Archivo de 7 JOINs/CTE/Ventanas), MongoDB Atlas (4 colecciones + compensación) y Pipeline ETL.
"""

from __future__ import annotations

import csv
from decimal import Decimal
import os
from pathlib import Path
import shutil
import subprocess

import pytest

from etl import pipeline_clinico
import mongo_db

ROOT = Path(__file__).resolve().parent.parent


def _encontrar_psql() -> str | None:
    ruta = shutil.which("psql")
    if ruta:
        return ruta
    candidato = Path(r"C:\Program Files\PostgreSQL\17\bin\psql.exe")
    return str(candidato) if candidato.is_file() else None


def test_cinco_sps_con_tablas_temporales(pg_conn):
    """Ejecuta los 5 SPs que emplean CREATE TEMP TABLE ... ON COMMIT DROP y verifica resultados."""
    llamadas = [
        ("sp_reporte_ranking_terapeutas", "CALL sp_reporte_ranking_terapeutas('c_t1', NULL)", (), "c_t1"),
        ("sp_reporte_evolucion_longitudinal", "CALL sp_reporte_evolucion_longitudinal(NULL, 'c_t2', NULL)", (), "c_t2"),
        ("sp_reporte_avance_planes", "CALL sp_reporte_avance_planes(NULL, 'c_t3', NULL)", (), "c_t3"),
        ("sp_reporte_indicadores_anonimizados", "CALL sp_reporte_indicadores_anonimizados('c_t4', NULL)", (), "c_t4"),
        ("sp_etl_extraer_pacientes_anonimizados", "CALL sp_etl_extraer_pacientes_anonimizados('c_t5', NULL)", (), "c_t5"),
    ]
    with pg_conn.cursor() as cur:
        for nombre, sql_call, params, cursor_name in llamadas:
            cur.execute(sql_call, params)
            cur.execute(f"FETCH ALL FROM {cursor_name}")
            filas = cur.fetchall()
            assert len(filas) > 0, f"El SP temporal {nombre} devolvió 0 filas."


def test_ocho_vistas_vw_integradas_via_sp(pg_conn):
    """Ejecuta los SPs que respaldan las 8 vistas vw_* del esquema PostgreSQL."""
    consultas_vistas = [
        ("vw_agenda_global", "CALL sp_consultar_agenda_global('cv1', NULL)", "cv1"),
        ("vw_asignaciones_vigentes", "CALL sp_consultar_asignaciones_vigentes('cv2', NULL)", "cv2"),
        ("vw_directorio_pacientes", "CALL sp_consultar_directorio_pacientes('cv3', NULL)", "cv3"),
        ("vw_directorio_terapeutas", "CALL sp_consultar_directorio_terapeutas('cv4', NULL)", "cv4"),
        ("vw_progreso_clinico", "CALL sp_consultar_progreso_clinico(NULL, 'cv5', NULL)", "cv5"),
        ("vw_alertas_activas", "CALL sp_consultar_alertas_activas(NULL, 'cv6', NULL)", "cv6"),
        ("vw_resultados_instrumentos", "CALL sp_consultar_resultados_instrumentos(NULL, 'cv7', NULL)", "cv7"),
        ("vw_reporte_auditoria", "CALL sp_consultar_auditoria(50, 'cv8', NULL)", "cv8"),
    ]
    with pg_conn.cursor() as cur:
        for vista, sql_call, cname in consultas_vistas:
            cur.execute(sql_call)
            cur.execute(f"FETCH ALL FROM {cname}")
            filas = cur.fetchall()
            assert len(filas) > 0, f"La vista {vista} vía SP no devolvió registros."


def test_triggers_auditoria_y_alerta_riesgo_con_rollback(pg_conn):
    """
    Valida reactividad real de triggers dentro de una transacción aislada con rollback:
      - trg_auditoria_paciente registra evento tras actualizar paciente.
      - trg_alerta_riesgo_instrumento genera alerta automática ante puntuación >= 15.00.
    """
    with pg_conn.cursor() as cur:
        cur.execute("CALL sp_consultar_auditoria(500, 'c_aud_antes', NULL)")
        cur.execute("FETCH ALL FROM c_aud_antes")
        aud_antes = len(cur.fetchall())

        cur.execute("CALL sp_establecer_contexto_auditoria(%s, %s, NULL)", (1, "127.0.0.1"))
        cur.execute(
            "CALL sp_actualizar_paciente(%s, %s, %s, %s, %s, NULL)",
            (33, "8180009999", "Carlos Enrique", "Aguilar", "Weber"),
        )
        cur.fetchone()

        cur.execute("CALL sp_consultar_auditoria(500, 'c_aud_despues', NULL)")
        cur.execute("FETCH ALL FROM c_aud_despues")
        aud_despues = len(cur.fetchall())
        assert aud_despues > aud_antes, "trg_auditoria_paciente no registró el evento UPDATE."

        # Probar trigger reactivo de alerta clínica ante puntuación >= 15 en aplicación #17 (GAD-7)
        cur.execute("CALL sp_consultar_alertas_activas(NULL, 'c_al_antes', NULL)")
        cur.execute("FETCH ALL FROM c_al_antes")
        alertas_antes = len(cur.fetchall())

        cur.execute("CALL sp_registrar_resultado_dimension(%s, %s, %s, NULL, NULL)", (17, 4, Decimal("18.00")))
        id_res, msg_res = cur.fetchone()
        assert id_res is not None, f"Falló sp_registrar_resultado_dimension: {msg_res}"

        cur.execute("CALL sp_consultar_alertas_activas(NULL, 'c_al_despues', NULL)")
        cur.execute("FETCH ALL FROM c_al_despues")
        alertas_despues = len(cur.fetchall())
        assert alertas_despues > alertas_antes, "trg_alerta_riesgo_instrumento no disparó alerta con puntuación 18.0."


def test_script_sql_06_joins_avanzados_ejecuta_sin_errores():
    """Valida estructura y ejecución limpia de sql/06_joins_y_consultas_avanzadas.sql (7 JOINs + CTE + Ventanas)."""
    archivo_sql = ROOT / "sql" / "06_joins_y_consultas_avanzadas.sql"
    assert archivo_sql.is_file()
    texto = archivo_sql.read_text(encoding="utf-8")
    for patron in ("INNER JOIN", "LEFT JOIN", "RIGHT JOIN", "FULL OUTER JOIN", "CROSS JOIN", "ROW_NUMBER", "RANK", "LAG", "SAVEPOINT", "ROLLBACK"):
        assert patron in texto.upper(), f"Falta cláusula requerida `{patron}` en 06_joins_y_consultas_avanzadas.sql"

    psql = _encontrar_psql()
    if not psql:
        pytest.skip("psql no disponible en PATH para ejecutar 06_joins_y_consultas_avanzadas.sql")

    env = os.environ.copy()
    env["PGPASSWORD"] = os.environ.get("DB_PASSWORD", "")
    res = subprocess.run(
        [
            psql,
            "-h",
            os.environ.get("DB_HOST", "localhost"),
            "-p",
            os.environ.get("DB_PORT", "5432"),
            "-U",
            os.environ.get("DB_USER", "usuario"),
            "-d",
            os.environ.get("DB_NAME", "BD"),
            "-v",
            "ON_ERROR_STOP=1",
            "-f",
            str(archivo_sql),
        ],
        env=env,
        capture_output=True,
        text=True,
        check=False,
    )
    assert res.returncode == 0, f"Error al ejecutar 06_joins_y_consultas_avanzadas.sql:\n{res.stderr}"


def test_mongodb_atlas_cuatro_colecciones_y_compensacion_pg(pg_conn):
    """
    Verifica conectividad real con MongoDB Atlas, >= 10 documentos en las 4 colecciones clínicas
    y compensación atómica cuando falla la llave foránea en PostgreSQL.
    """
    ok, msg, conteos = mongo_db.verificar_conexion_mongo()
    assert ok is True, f"MongoDB Atlas no disponible: {msg}"

    for coleccion in mongo_db.COLECCIONES_REQUERIDAS:
        assert coleccion in conteos
        assert conteos[coleccion] >= 10, f"La colección `{coleccion}` tiene {conteos[coleccion]} docs (< 10)."

    docs_antes = conteos[mongo_db.COLECCION_BITACORAS]

    # Intentar guardar bitácora para paciente inexistente (999999) -> PG rechaza FK y MongoDB compensa eliminando
    mongo_id, id_ref, msg_comp = mongo_db.guardar_bitacora_coordinada(
        pg_conn,
        999999,
        {
            "estado_animo": "Tranquilo",
            "intensidad": 4,
            "energia": 7,
            "sueno_horas": 7.5,
            "notas_libres": "Prueba de compensación automática pytest",
        },
    )
    assert mongo_id is None and id_ref is None, f"Debió fallar FK y compensar: {msg_comp}"

    _, _, conteos_despues = mongo_db.verificar_conexion_mongo()
    assert conteos_despues[mongo_db.COLECCION_BITACORAS] == docs_antes, (
        "La compensación falló: quedó un documento huérfano en bitacoras_emocionales."
    )


def test_pipeline_etl_hibrido_anonimizado():
    """Ejecuta el Pipeline ETL (PG vía SP + MongoDB Atlas) y valida salidas y ausencia de PII."""
    resumen, salidas = pipeline_clinico.ejecutar_pipeline_etl()

    assert resumen["registros_extraidos"]["pacientes_postgresql"] >= 10
    assert resumen["registros_extraidos"]["bitacoras_mongodb"] >= 10
    corr = resumen["analisis_estadistico"]["correlacion_sueno_vs_intensidad"]
    assert corr is None or (-1.0 <= corr <= 1.0)

    csv_path = salidas["csv"]
    xlsx_path = salidas["xlsx"]
    json_path = salidas["json"]

    for p in (csv_path, xlsx_path, json_path):
        assert p.is_file() and p.stat().st_size > 100, f"Salida ETL faltante o vacía: {p}"

    with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
        lector = csv.DictReader(fh)
        columnas = set(lector.fieldnames or [])
        assert "paciente_anon_id" in columnas
        for col_pii in ("correo", "telefono", "nombres", "apellido_paterno", "password_hash"):
            assert col_pii not in columnas, f"Columna PII `{col_pii}` expuesta en CSV del ETL."
        filas = list(lector)
        assert len(filas) >= 10
        assert all(f["paciente_anon_id"].startswith("PAC-") for f in filas)


def test_compensacion_mongo_al_reeditar_nota_soap_existente():
    """
    Si falla PostgreSQL al actualizar una Nota SOAP existente (fue_nuevo=False),
    MongoDB debe restaurar el documento previo en resumenes_sesion_soap y eliminar
    el registro del historial para mantener consistencia estricta.
    """
    db = mongo_db.obtener_bd_mongo()
    soap_existente = db[mongo_db.COLECCION_RESUMENES].find_one({})
    assert soap_existente is not None, "Debe existir al menos un documento SOAP en MongoDB Atlas."

    id_sesion = int(soap_existente["id_sesion_pg"])
    version_orig = soap_existente["version_actual"]
    nota_orig = dict(soap_existente["nota_soap"])
    hist_antes = db[mongo_db.COLECCION_HISTORIAL].count_documents({"id_sesion_pg": id_sesion})

    class _ConexionFallida:
        def cursor(self):
            raise RuntimeError("Fallo simulado de conectividad PostgreSQL")

        def rollback(self):
            pass

        def commit(self):
            pass

    mongo_id, id_ref, msg = mongo_db.guardar_resumen_soap_coordinado(
        conn_pg=_ConexionFallida(),
        id_sesion=id_sesion,
        id_paciente=int(soap_existente["id_paciente_pg"]),
        id_terapeuta=int(soap_existente["id_terapeuta_pg"]),
        fecha_sesion=str(soap_existente.get("fecha_sesion", "2026-10-18")),
        transcripcion_texto="Texto que debe ser revertido por compensación",
        nota_soap={"subjetivo": "FALLO", "objetivo": "FALLO", "analisis": "FALLO", "plan": "FALLO"},
        resumen_automatico="Resumen temporal que no debe persistir",
        palabras_clave=["prueba"],
        nota_extensa_terapeuta="Temporal",
        editado_por_usuario_pg=1,
        motivo_cambio="Simulación de fallo PG",
    )
    assert mongo_id is None and id_ref is None
    assert "compensado" in msg.lower()

    soap_despues = db[mongo_db.COLECCION_RESUMENES].find_one({"id_sesion_pg": id_sesion})
    hist_despues = db[mongo_db.COLECCION_HISTORIAL].count_documents({"id_sesion_pg": id_sesion})
    assert soap_despues["version_actual"] == version_orig
    assert soap_despues["nota_soap"] == nota_orig
    assert hist_despues == hist_antes


def test_catalogos_semilla_minimo_diez_y_once_triggers(pg_conn):
    """Verifica >= 10 registros en dominios clave, 11 triggers activos y 0 SPs sin bloque EXCEPTION."""
    with pg_conn.cursor() as cur:
        for tabla in (
            "paciente",
            "terapeuta",
            "especialidad",
            "asignacion_terapeuta_paciente",
            "sesion",
            "plan_terapeutico",
            "objetivo",
            "instrumento",
            "dimension_instrumento",
            "tipo_alerta",
            "alerta",
        ):
            cur.execute(f"SELECT COUNT(*) FROM public.{tabla}")
            total = cur.fetchone()[0]
            assert total >= 10, f"Tabla {tabla} tiene {total} registros (< 10 requeridos)."

        cur.execute(
            """
            SELECT COUNT(*)
            FROM pg_trigger t
            JOIN pg_class c ON t.tgrelid = c.oid
            JOIN pg_namespace n ON c.relnamespace = n.oid
            WHERE n.nspname = 'public' AND NOT t.tgisinternal
            """
        )
        assert cur.fetchone()[0] >= 11

        cur.execute(
            """
            SELECT p.proname
            FROM pg_proc p
            JOIN pg_namespace n ON p.pronamespace = n.oid
            WHERE n.nspname = 'public' AND p.prokind = 'p'
              AND lower(p.prosrc) NOT LIKE '%exception%'
            """
        )
        sin_exc = [r[0] for r in cur.fetchall()]
        assert sin_exc == [], f"SPs sin bloque EXCEPTION WHEN OTHERS: {sin_exc}"


def test_documento_docx_sin_ligas_externas_y_con_diagramas():
    """Valida conformidad estricta del .docx: 0 URLs/hipervínculos externos, diagramas incrustados y citas APA."""
    import re
    import docx
    from docx.oxml.ns import qn

    ruta_docx = ROOT / "docs" / "Proy Final Clinica Terapeutica longitudinal.docx"
    assert ruta_docx.is_file()
    doc = docx.Document(str(ruta_docx))

    ext_rels = [r.target_ref for r in doc.part.rels.values() if r.is_external]
    assert ext_rels == [], f"Relaciones externas prohibidas en .docx: {ext_rels}"

    xml_hl = doc.element.body.findall(".//" + qn("w:hyperlink"))
    assert len(xml_hl) == 0, f"Existen {len(xml_hl)} elementos w:hyperlink en el .docx."

    textos = [p.text for p in doc.paragraphs]
    for tbl in doc.tables:
        for row in tbl.rows:
            for cell in row.cells:
                textos.append(cell.text)
    completo = "\n".join(textos)

    urls = re.findall(r"(?:https?://\S+|www\.\S+|diagrams\.net\S*)", completo, flags=re.I)
    assert urls == [], f"URLs externas detectadas en el texto del .docx: {urls}"

    blips = sum(p._p.xml.count("<a:blip ") for p in doc.paragraphs)
    assert blips >= 23, f"Faltan diagramas/evidencias incrustados en .docx (actual: {blips})."

    citas_apa = set(re.findall(r"\([A-ZÁÉÍÓÚÑ][^)]{2,60},\s*20\d{2}\)", completo))
    assert len(citas_apa) >= 7, f"Citas APA en texto insuficientes: {citas_apa}"
