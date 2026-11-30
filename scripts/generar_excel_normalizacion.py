#!/usr/bin/env python3
"""
Generador del libro Excel de Normalización (1FN -> 2FN -> 3FN) y Diccionario de Datos
del Sistema de Gestión Clínica (Equipo 01).

Parsea directamente `backup_BD.sql` y `sql/` para mantener el diccionario de las 30 tablas,
8 vistas, 9 triggers y 78 Stored Procedures 100% sincronizado con el esquema real.

Salida:
    docs/Normalizacion_3FN_y_Diccionario_Equipo01.xlsx
"""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Dict, List, Set, Tuple

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side

ROOT = Path(__file__).resolve().parent.parent
BACKUP_SQL = ROOT / "backup_BD.sql"
OUTPUT_XLSX = ROOT / "docs" / "Normalizacion_3FN_y_Diccionario_Equipo01.xlsx"

DOMINIO_TABLAS: Dict[str, Tuple[str, str]] = {
    "rol": ("Seguridad y RBAC", "Catálogo de roles del sistema (1=Admin, 2=Terapeuta, 3=Paciente)."),
    "permiso": ("Seguridad y RBAC", "Catálogo de permisos granulares por acción clínica o administrativa."),
    "rol_permiso": ("Seguridad y RBAC", "Tabla puente N:M entre roles y permisos autorizados."),
    "estado_usuario": ("Seguridad y RBAC", "Catálogo de estados de cuenta (1=Activo, 2=Inactivo)."),
    "usuario": ("Seguridad y RBAC", "Credenciales de acceso (correo único y hash Werkzeug), rol y último acceso."),
    "auditoria": ("Seguridad y Auditoría", "Bitácora inmutable alimentada por 8 triggers (usuario, IP, tabla, acción, fecha)."),
    "estado_paciente": ("Directorio Clínico", "Catálogo de estados del paciente (1=Activo, 2=Baja Lógica, 3=En Pausa)."),
    "paciente": ("Directorio Clínico", "Datos demográficos y estatus lógico del paciente (relación 1:1 con usuario)."),
    "estado_terapeuta": ("Directorio Clínico", "Catálogo de estados del terapeuta (1=Activo, 2=Vacaciones, 3=Baja)."),
    "terapeuta": ("Directorio Clínico", "Datos profesionales y cédula única del terapeuta (relación 1:1 con usuario)."),
    "especialidad": ("Directorio Clínico", "Catálogo de especialidades clínicas (TCC, Terapia Familiar, Ansiedad, etc.)."),
    "terapeuta_especialidad": ("Directorio Clínico", "Tabla puente N:M entre terapeutas y sus especialidades certificadas."),
    "estado_asignacion": ("Vinculación Clínica", "Catálogo de estados de asignación (1=Vigente, 2=Finalizada)."),
    "asignacion_terapeuta_paciente": ("Vinculación Clínica", "Relación terapéutica vigente o histórica entre terapeuta y paciente."),
    "modalidad_sesion": ("Agenda y Sesiones", "Catálogo de modalidades de atención (1=Presencial, 2=Virtual)."),
    "estado_sesion": ("Agenda y Sesiones", "Catálogo de estados de cita (1=Programada, 2=Completada, 3=Cancelada)."),
    "sesion": ("Agenda y Sesiones", "Agenda clínica vinculada a una asignación, con validación CHECK y trigger anti-empalme."),
    "estado_plan": ("Seguimiento Terapéutico", "Catálogo de estados del plan (1=Activo, 2=Completado)."),
    "plan_terapeutico": ("Seguimiento Terapéutico", "Plan de intervención longitudinal asociado a una asignación vigente."),
    "estado_objetivo": ("Seguimiento Terapéutico", "Catálogo de estados de objetivo (1=Pendiente, 2=Logrado)."),
    "objetivo": ("Seguimiento Terapéutico", "Metas terapéuticas concretas pertenecientes a un plan terapéutico."),
    "historial_objetivo": ("Seguimiento Terapéutico", "Registro longitudinal de porcentaje de avance; al llegar a 100% dispara trigger reactivo."),
    "instrumento": ("Evaluación Psicométrica", "Catálogo de 10 instrumentos psicométricos simulados (PHQ-9, GAD-7, PSS-10, WHO-5, BDI-II, BAI, ISI, DASS-21, Rosenberg, MBI-SS)."),
    "dimension_instrumento": ("Evaluación Psicométrica", "Dimensiones o subescalas evaluadas por cada instrumento psicométrico."),
    "aplicacion_instrumento": ("Evaluación Psicométrica", "Instancia de aplicación asignada a un paciente con puente `id_documento_mongo`."),
    "resultado_instrumento": ("Evaluación Psicométrica", "Puntuación numérica por dimensión; puntuaciones >= 15 disparan alerta automática."),
    "tipo_alerta": ("Alertas Clínicas", "Catálogo de categorías y niveles de severidad de alertas clínicas."),
    "alerta": ("Alertas Clínicas", "Alertas generadas automáticamente por trigger o seguimiento clínico con estado de atención."),
    "referencia_bitacora": ("Puente PG <-> MongoDB", "Índice relacional que enlaza al paciente con cada documento de `bitacoras_emocionales`."),
    "referencia_resumen": ("Puente PG <-> MongoDB", "Índice relacional que enlaza cada sesión con su Nota SOAP en `resumenes_sesion_soap`."),
}


def parsear_backup_sql(ruta: Path) -> Dict[str, object]:
    texto = ruta.read_text(encoding="utf-8", errors="replace")

    tablas: Dict[str, List[Dict[str, str]]] = {}
    pks: Dict[str, Set[str]] = {}
    uniques: Dict[str, Set[str]] = {}
    fks: Dict[str, Dict[str, str]] = {}
    checks: Dict[str, List[str]] = {}

    # 1. CREATE TABLE public.<tabla> ( ... );
    table_re = re.compile(
        r"CREATE\s+TABLE\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\((.*?)\n\);",
        re.IGNORECASE | re.DOTALL,
    )
    for m in table_re.finditer(texto):
        tname = m.group(1).lower()
        body = m.group(2)
        cols: List[Dict[str, str]] = []
        for raw_line in body.splitlines():
            line = raw_line.strip().rstrip(",")
            if not line or line.startswith("--"):
                continue
            if line.upper().startswith("CONSTRAINT "):
                checks.setdefault(tname, []).append(line)
                continue
            # Columna: nombre tipo [DEFAULT ...] [NOT NULL]
            parts = line.split(None, 1)
            if len(parts) < 2:
                continue
            col_name = parts[0].strip('"').lower()
            rest = parts[1]
            not_null = "NOT NULL" in rest.upper()
            default_match = re.search(r"DEFAULT\s+(.+?)(?:\s+NOT\s+NULL|$)", rest, re.IGNORECASE)
            default_val = default_match.group(1).strip() if default_match else ""
            tipo = re.sub(r"\s+DEFAULT\s+.+$", "", rest, flags=re.IGNORECASE)
            tipo = re.sub(r"\s+NOT\s+NULL\b", "", tipo, flags=re.IGNORECASE).strip()
            cols.append(
                {
                    "columna": col_name,
                    "tipo": tipo,
                    "nulo": "NO" if not_null else "SÍ",
                    "default": default_val,
                }
            )
        tablas[tname] = cols

    # 2. PRIMARY KEY y UNIQUE vía ALTER TABLE ONLY public.<tabla> ADD CONSTRAINT ...
    pk_re = re.compile(
        r"ALTER\s+TABLE\s+ONLY\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)\s+ADD\s+CONSTRAINT\s+\S+\s+PRIMARY\s+KEY\s*\(([^)]+)\)",
        re.IGNORECASE,
    )
    for m in pk_re.finditer(texto):
        tname = m.group(1).lower()
        for c in m.group(2).split(","):
            pks.setdefault(tname, set()).add(c.strip().strip('"').lower())

    uq_re = re.compile(
        r"ALTER\s+TABLE\s+ONLY\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)\s+ADD\s+CONSTRAINT\s+\S+\s+UNIQUE\s*\(([^)]+)\)",
        re.IGNORECASE,
    )
    for m in uq_re.finditer(texto):
        tname = m.group(1).lower()
        for c in m.group(2).split(","):
            uniques.setdefault(tname, set()).add(c.strip().strip('"').lower())

    fk_re = re.compile(
        r"ALTER\s+TABLE\s+ONLY\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)\s+ADD\s+CONSTRAINT\s+\S+\s+FOREIGN\s+KEY\s*\(([^)]+)\)\s+REFERENCES\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)\(([^)]+)\)",
        re.IGNORECASE,
    )
    for m in fk_re.finditer(texto):
        tname = m.group(1).lower()
        col = m.group(2).strip().strip('"').lower()
        ref_t = m.group(3).lower()
        ref_c = m.group(4).strip().strip('"').lower()
        fks.setdefault(tname, {})[col] = f"{ref_t}({ref_c})"

    # 3. Vistas, Triggers y Stored Procedures
    vistas = sorted(
        {
            m.group(1).lower()
            for m in re.finditer(r"CREATE\s+(?:OR\s+REPLACE\s+)?VIEW\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)", texto, re.IGNORECASE)
        }
    )
    triggers = sorted(
        {
            (m.group(1).lower(), m.group(2).lower())
            for m in re.finditer(
                r"CREATE\s+TRIGGER\s+([a-zA-Z_][a-zA-Z0-9_]*)\s+.*?\s+ON\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)",
                texto,
                re.IGNORECASE,
            )
        }
    )
    sps: List[Tuple[str, bool]] = []
    seen_sp: Set[str] = set()
    proc_re = re.compile(
        r"CREATE\s+(?:OR\s+REPLACE\s+)?PROCEDURE\s+public\.([a-zA-Z_][a-zA-Z0-9_]*)\s*\(.*?\)\s*LANGUAGE",
        re.IGNORECASE | re.DOTALL,
    )
    for m in proc_re.finditer(texto):
        sp_name = m.group(1).lower()
        if sp_name in seen_sp:
            continue
        seen_sp.add(sp_name)
        end_pos = texto.find("$$;", m.end())
        body = texto[m.end():end_pos] if end_pos != -1 else ""
        usa_temp = bool(re.search(r"\bCREATE\s+(?:TEMP|TEMPORARY)\s+TABLE\b", body, re.IGNORECASE))
        sps.append((sp_name, usa_temp))
    sps.sort(key=lambda x: x[0])

    return {
        "tablas": tablas,
        "pks": pks,
        "uniques": uniques,
        "fks": fks,
        "checks": checks,
        "vistas": vistas,
        "triggers": triggers,
        "sps": sps,
    }


def _estilizar_tabla(ws, titulo: str, subtitulo: str, headers: List[str], filas: List[List[object]]) -> None:
    fill_tit = PatternFill("solid", fgColor="1E3A8A")
    fill_sub = PatternFill("solid", fgColor="DBEAFE")
    fill_hdr = PatternFill("solid", fgColor="2563EB")
    fill_alt = PatternFill("solid", fgColor="F8FAFC")
    font_tit = Font(color="FFFFFF", bold=True, size=13)
    font_sub = Font(color="1E3A8A", italic=True, size=10)
    font_hdr = Font(color="FFFFFF", bold=True, size=10)
    borde = Border(
        left=Side(style="thin", color="CBD5E1"),
        right=Side(style="thin", color="CBD5E1"),
        top=Side(style="thin", color="CBD5E1"),
        bottom=Side(style="thin", color="CBD5E1"),
    )

    ncols = max(1, len(headers))
    ws.merge_cells(start_row=1, start_column=1, end_row=1, end_column=ncols)
    c1 = ws.cell(row=1, column=1, value=titulo)
    c1.fill = fill_tit
    c1.font = font_tit
    c1.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[1].height = 28

    ws.merge_cells(start_row=2, start_column=1, end_row=2, end_column=ncols)
    c2 = ws.cell(row=2, column=1, value=subtitulo)
    c2.fill = fill_sub
    c2.font = font_sub
    c2.alignment = Alignment(horizontal="left", vertical="center")
    ws.row_dimensions[2].height = 20

    for idx, h in enumerate(headers, start=1):
        cell = ws.cell(row=4, column=idx, value=h)
        cell.fill = fill_hdr
        cell.font = font_hdr
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = borde
    ws.row_dimensions[4].height = 24

    for r_i, fila in enumerate(filas, start=5):
        for c_i, val in enumerate(fila, start=1):
            cell = ws.cell(row=r_i, column=c_i, value=val)
            cell.alignment = Alignment(vertical="top", wrap_text=True)
            cell.border = borde
            if r_i % 2 == 0:
                cell.fill = fill_alt

    ws.freeze_panes = "A5"
    ws.auto_filter.ref = f"A4:{ws.cell(row=4, column=ncols).column_letter}{max(4, 4 + len(filas))}"

    for c_i in range(1, ncols + 1):
        max_len = len(str(headers[c_i - 1]))
        for r_i in range(5, 5 + len(filas)):
            v = ws.cell(row=r_i, column=c_i).value
            if v is not None:
                line_len = max(len(ln) for ln in str(v).splitlines()) if str(v) else 0
                max_len = max(max_len, line_len)
        col_letter = ws.cell(row=4, column=c_i).column_letter
        ws.column_dimensions[col_letter].width = min(max(max_len + 4, 14), 52)


def generar_excel() -> Path:
    meta = parsear_backup_sql(BACKUP_SQL)
    tablas: Dict[str, List[Dict[str, str]]] = meta["tablas"]  # type: ignore[assignment]
    pks: Dict[str, Set[str]] = meta["pks"]  # type: ignore[assignment]
    uniques: Dict[str, Set[str]] = meta["uniques"]  # type: ignore[assignment]
    fks: Dict[str, Dict[str, str]] = meta["fks"]  # type: ignore[assignment]
    vistas: List[str] = meta["vistas"]  # type: ignore[assignment]
    triggers: List[Tuple[str, str]] = meta["triggers"]  # type: ignore[assignment]
    sps: List[Tuple[str, bool]] = meta["sps"]  # type: ignore[assignment]

    wb = Workbook()

    # 1. Portada y Resumen
    ws0 = wb.active
    ws0.title = "Portada y Resumen"
    filas_portada = [
        ["Proyecto", "Plataforma web para seguimiento terapéutico y evaluación longitudinal de salud mental"],
        ["Materia", "Bases de Datos Avanzadas — Universidad de Monterrey (UDEM)"],
        ["Equipo Oficial", "Equipo 01 (4 integrantes oficiales)"],
        ["Integrante 1", "Rebeca Laredo González (613587)"],
        ["Integrante 2", "Santiago Cano García (624360)"],
        ["Integrante 3", "Juan Elizondo (673425)"],
        ["Integrante 4", "Carlos Enrique Aguilar Sánchez (685718)"],
        ["Arquitectura Híbrida", "PostgreSQL 17 (3FN relacional, SPs exclusivos) + MongoDB Atlas (4 colecciones documentales)"],
        ["Tablas en 3FN (PostgreSQL)", len(tablas)],
        ["Vistas (vw_*)", len(vistas)],
        ["Stored Procedures (sp_*)", len(sps)],
        ["SPs con Tablas Temporales", sum(1 for _, t in sps if t)],
        ["Triggers activos (trg_*)", len(triggers)],
        ["Colecciones MongoDB Atlas", 4],
        ["Fecha de generación (UTC)", datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")],
        ["Fuente de verdad", "backup_BD.sql + sql/*.sql + mongo_db.py"],
    ]
    _estilizar_tabla(
        ws0,
        "Normalización a 3FN y Diccionario de Datos — Sistema de Gestión Clínica (Equipo 01)",
        "Documento generado automáticamente desde el esquema oficial PostgreSQL 17 y MongoDB Atlas.",
        ["Concepto", "Detalle"],
        filas_portada,
    )

    # 2. 0FN -> 1FN
    ws1 = wb.create_sheet("01_Sin_Normalizar_y_1FN")
    filas_1fn = [
        [
            "Expediente_Clinico_0FN (Sin Normalizar)",
            "id_expediente, correo_paciente, password, nombre_paciente, telefonos, terapeuta_nombre, especialidades_csv ('TCC, Ansiedad'), citas_repetidas ('2026-10-18|Presencial|Completada; 2026-10-25|Virtual|Programada'), objetivos_y_avances_csv, escalas_y_puntajes_csv, notas_bitacora_y_soap",
            "Viola 1FN: contiene grupos repetitivos y atributos multivaluados (especialidades, múltiples sesiones, múltiples objetivos/avances, múltiples dimensiones psicométricas) y mezcla datos estructurados con texto clínico variable.",
            "Separar grupos repetitivos en relaciones con atributos atómicos y llaves primarias propias; delegar documentos no estructurados/variables (bitácoras, respuestas dinámicas de cuestionarios, transcripciones/SOAP) a MongoDB con referencia en PostgreSQL.",
        ],
        [
            "Usuario_y_Perfil_1FN",
            "id_usuario (PK), correo, password_hash, rol_nombre, permisos_csv, estado_usuario, nombres, apellidos, cedula_o_fecha_nac",
            "Cumple atomicidad parcial, pero aún mezcla entidades distintas (Paciente vs Terapeuta) y lista de permisos repetitiva.",
            "Descomponer en `usuario`, `paciente`, `terapeuta`, `rol_permiso` y `terapeuta_especialidad` (avanza a 2FN).",
        ],
        [
            "Asignacion_Sesion_1FN",
            "id_asignacion, id_sesion (PK compuesta), id_terapeuta, nombre_terapeuta, id_paciente, nombre_paciente, fecha, hora_inicio, hora_fin, modalidad_nombre, estado_sesion_nombre",
            "Atributos atómicos (1FN cumplida), pero `nombre_terapeuta` y `nombre_paciente` dependen parcialmente de la llave compuesta.",
            "Eliminar dependencias parciales en 2FN separando `asignacion_terapeuta_paciente` y `sesion`.",
        ],
        [
            "Plan_Objetivo_Avance_1FN",
            "id_plan, id_objetivo, id_historial (PK compuesta), desc_plan, nombre_objetivo, porcentaje_avance, fecha_registro, estado_objetivo",
            "Atributos atómicos (1FN cumplida), pero `desc_plan` depende solo de `id_plan` y `nombre_objetivo` depende solo de `id_objetivo`.",
            "Descomponer en `plan_terapeutico`, `objetivo` e `historial_objetivo` en 2FN.",
        ],
        [
            "Instrumento_Resultado_1FN",
            "id_aplicacion, id_dimension (PK compuesta), nombre_instrumento, nombre_dimension, puntuacion_bruta, id_paciente, id_terapeuta, id_documento_mongo",
            "Atributos atómicos (1FN cumplida), pero `nombre_instrumento` depende de `id_instrumento` y `id_paciente` depende solo de `id_aplicacion`.",
            "Separar `instrumento`, `dimension_instrumento`, `aplicacion_instrumento` y `resultado_instrumento` en 2FN.",
        ],
    ]
    _estilizar_tabla(
        ws1,
        "Paso 1 — Forma Sin Normalizar (0FN) hacia Primera Forma Normal (1FN)",
        "Eliminación de grupos repetitivos y atributos multivaluados; definición de atomicidad y frontera PG vs MongoDB.",
        ["Relación / Vista Inicial", "Atributos", "Anomalía / Violación Detectada", "Acción de Normalización"],
        filas_1fn,
    )

    # 3. 2FN
    ws2 = wb.create_sheet("02_Segunda_Forma_Normal_2FN")
    filas_2fn = [
        ["rol_permiso", "(id_rol, id_permiso)", "Se eliminan atributos descriptivos del permiso o rol de la tabla puente; solo se almacenan las FK compuestas.", "Cumple 2FN"],
        ["terapeuta_especialidad", "(id_terapeuta, id_especialidad)", "Rompe relación N:M entre terapeutas y especialidades; elimina duplicación del nombre de especialidad por terapeuta.", "Cumple 2FN"],
        ["asignacion_terapeuta_paciente", "id_asignacion (PK)", "Separa la relación clínica vigente de las citas individuales; evita repetir terapeuta/paciente en cada sesión.", "Cumple 2FN"],
        ["sesion", "id_sesion (PK) -> FK id_asignacion", "Todos los atributos (fecha, hora_inicio, hora_fin, id_modalidad, id_estado_sesion) dependen funcionalmente de `id_sesion`.", "Cumple 2FN"],
        ["plan_terapeutico / objetivo / historial_objetivo", "id_plan -> id_objetivo -> id_historial", "Cada nivel jerárquico tiene su propia PK surrogada eliminando dependencias parciales de planes y objetivos.", "Cumple 2FN"],
        ["instrumento / dimension_instrumento", "id_instrumento -> id_dimension", "La definición de cada subescala depende exclusivamente de `id_dimension` (FK `id_instrumento`).", "Cumple 2FN"],
        ["aplicacion_instrumento / resultado_instrumento", "id_aplicacion -> id_resultado", "Los metadatos de asignación y enlace `id_documento_mongo` viven una vez por aplicación; cada dimensión numérica se guarda en `resultado_instrumento`.", "Cumple 2FN"],
        ["referencia_bitacora / referencia_resumen", "id_referencia (PK)", "Enlaza atómicamente `id_paciente` o `id_sesion` con el ObjectId (`id_documento_mongo`) en MongoDB Atlas.", "Cumple 2FN"],
    ]
    _estilizar_tabla(
        ws2,
        "Paso 2 — Segunda Forma Normal (2FN)",
        "Eliminación total de dependencias funcionales parciales sobre llaves primarias compuestas.",
        ["Entidad / Grupo en 2FN", "Llave Primaria", "Justificación de Eliminación de Dependencias Parciales", "Estado"],
        filas_2fn,
    )

    # 4. 3FN
    ws3 = wb.create_sheet("03_Tercera_Forma_Normal_3FN")
    filas_3fn = [
        ["usuario -> rol, estado_usuario", "id_rol, id_estado_usuario", "Elimina dependencia transitiva `id_usuario -> id_rol -> nombre_rol/descripcion` y permite control estricto de cuentas inactivas.", "3FN verificada"],
        ["paciente -> estado_paciente", "id_estado_paciente", "Permite baja lógica obligatoria (R3: Activo/Baja Lógica/En Pausa) sin repetir cadenas de estado ni usar DELETE físico.", "3FN verificada"],
        ["terapeuta -> estado_terapeuta", "id_estado_terapeuta", "Desacopla catálogo de disponibilidad/baja lógica del terapeuta (Activo/Vacaciones/Baja).", "3FN verificada"],
        ["asignacion_terapeuta_paciente -> estado_asignacion", "id_estado_asignacion", "Desacopla el ciclo de vida de la asignación (Vigente/Finalizada) eliminando redundancia textual.", "3FN verificada"],
        ["sesion -> modalidad_sesion, estado_sesion", "id_modalidad, id_estado_sesion", "Elimina dependencias transitivas de modalidad (Presencial/Virtual) y estado (Programada/Completada/Cancelada).", "3FN verificada"],
        ["plan_terapeutico -> estado_plan", "id_estado_plan", "Desacopla el estatus del plan (Activo/Completado) actualizado reactivamente por `trg_progreso_reactivo_objetivo`.", "3FN verificada"],
        ["objetivo -> estado_objetivo", "id_estado_objetivo", "Desacopla estatus (Pendiente/Logrado) actualizado reactivamente al alcanzar 100% en `historial_objetivo`.", "3FN verificada"],
        ["alerta -> tipo_alerta", "id_tipo_alerta", "Elimina dependencia transitiva `id_alerta -> tipo_alerta -> nivel_severidad`, estandarizando alertas generadas por trigger.", "3FN verificada"],
        ["terapeuta_especialidad -> especialidad", "id_especialidad", "Catálogo único de especialidades evitando variaciones ortográficas o anomalías de actualización.", "3FN verificada"],
        ["Frontera 3FN vs NoSQL (MongoDB Atlas)", "id_documento_mongo", "Los datos semiestructurados con esquema variable (preguntas/respuestas abiertas de cuestionarios, bitácoras con detonantes/etiquetas, transcripciones y versiones SOAP) se almacenan en 4 colecciones MongoDB sin romper 3FN en PostgreSQL.", "Arquitectura Híbrida R5"],
    ]
    _estilizar_tabla(
        ws3,
        "Paso 3 — Tercera Forma Normal (3FN) y Decisión de Arquitectura Híbrida",
        "Eliminación de dependencias transitivas mediante 9 catálogos normalizados y separación relacional vs documental (30 tablas PG + 4 colecciones MongoDB).",
        ["Transformación a 3FN", "FK / Enlace", "Dependencia Transitiva Eliminada y Beneficio de Integridad", "Validación"],
        filas_3fn,
    )

    # 5. Diccionario de Datos (30 tablas reales de PostgreSQL)
    ws4 = wb.create_sheet("04_Diccionario_PG_30_Tablas")
    filas_dic: List[List[object]] = []
    for tname in sorted(tablas.keys()):
        dominio, desc_tabla = DOMINIO_TABLAS.get(tname, ("General", "Entidad del modelo relacional."))
        t_pks = pks.get(tname, set())
        t_uqs = uniques.get(tname, set())
        t_fks = fks.get(tname, {})
        for col in tablas[tname]:
            cname = col["columna"]
            rest_tags: List[str] = []
            if cname in t_pks:
                rest_tags.append("PK")
            if cname in t_fks:
                rest_tags.append("FK")
            if cname in t_uqs:
                rest_tags.append("UNIQUE")
            if col["nulo"] == "NO":
                rest_tags.append("NOT NULL")
            filas_dic.append(
                [
                    tname,
                    dominio,
                    cname,
                    col["tipo"],
                    ", ".join(rest_tags) if rest_tags else "NULL permitido",
                    t_fks.get(cname, "—"),
                    col["default"] or "—",
                    desc_tabla,
                ]
            )
    _estilizar_tabla(
        ws4,
        f"Diccionario de Datos Relacional — PostgreSQL 17 ({len(tablas)} Tablas, {len(filas_dic)} Columnas)",
        "Extraído automáticamente de backup_BD.sql (esquema public, 3FN).",
        ["Tabla", "Dominio", "Columna", "Tipo de Dato", "Restricciones", "Referencia FK", "Default", "Propósito de la Entidad"],
        filas_dic,
    )

    # 6. Esquema MongoDB Atlas (4 colecciones)
    ws5 = wb.create_sheet("05_Esquema_MongoDB_4_Col")
    filas_mongo = [
        [
            "cuestionarios_instrumentos",
            "tipo_documento ('plantilla'|'respuesta'), id_instrumento_pg, id_aplicacion_pg, id_paciente_pg, codigo, titulo, preguntas[] / respuestas[], fecha_respuesta",
            "(tipo_documento, id_instrumento_pg); (id_aplicacion_pg); (id_paciente_pg, fecha_respuesta DESC)",
            "aplicacion_instrumento.id_documento_mongo",
            "Cada escala psicométrica (PHQ-9, GAD-7, PSS-10, WHO-5) tiene distinta cantidad de ítems, opciones y campos abiertos; MongoDB evita tablas EAV rígidas.",
        ],
        [
            "bitacoras_emocionales",
            "id_paciente_pg, fecha_registro, estado_animo, intensidad (1-10), energia (1-10), sueno_horas, detonantes[], pensamientos, estrategias_usadas[], notas_libres, etiquetas[]",
            "(id_paciente_pg, fecha_registro DESC)",
            "referencia_bitacora.id_documento_mongo",
            "Arreglos de longitud variable (detonantes, estrategias, etiquetas) y narrativa emocional libre del paciente; alimenta Highcharts y correlación del ETL.",
        ],
        [
            "resumenes_sesion_soap",
            "id_sesion_pg (UNIQUE), id_paciente_pg, id_terapeuta_pg, fecha_sesion, transcripcion_texto, nota_soap {subjetivo, objetivo, analisis, plan}, resumen_automatico_simulado, palabras_clave[], nota_extensa_terapeuta, version_actual",
            "(id_sesion_pg UNIQUE); (id_terapeuta_pg, fecha_sesion DESC); (id_paciente_pg, fecha_sesion DESC)",
            "referencia_resumen.id_documento_mongo",
            "Documentos extensos con subdocumentos SOAP anidados y texto de transcripción variable de cada consulta clínica.",
        ],
        [
            "historial_ediciones_clinicas",
            "id_documento_origen, id_sesion_pg, version, editado_por_usuario_pg, fecha_edicion, motivo_cambio, snapshot_previo {nota_soap, resumen_automatico_simulado, version}, nota_extensa",
            "(id_documento_origen, version DESC); (id_sesion_pg)",
            "Enlazado a resumenes_sesion_soap._id y sesion.id_sesion",
            "Trazabilidad documental de versiones previas cada vez que el terapeuta revisa o edita una Nota SOAP sin sobrescribir evidencia clínica.",
        ],
    ]
    _estilizar_tabla(
        ws5,
        "Esquema Documental — MongoDB Atlas (Base: clinica_salud_mental — 4 Colecciones)",
        "Diseño NoSQL coordinado con PostgreSQL mediante SPs y compensación atómica ante fallos (Regla R5).",
        ["Colección", "Campos Principales (JSON / BSON)", "Índices Definidos", "Puente con PostgreSQL", "Justificación NoSQL"],
        filas_mongo,
    )

    # 7. Inventario de Objetos Avanzados PG (Vistas, Triggers, SPs)
    ws6 = wb.create_sheet("06_Objetos_Avanzados_PG")
    filas_obj: List[List[object]] = []
    for v in vistas:
        filas_obj.append(["Vista (vw_*)", v, "PostgreSQL public", "Integrada en Flask vía SP (0 SQL crudo en Python)"])
    for trg, tbl in triggers:
        tipo_trg = "Auditoría automática" if "auditoria" in trg else "Integridad / Lógica reactiva"
        filas_obj.append(["Trigger (trg_*)", trg, f"Tabla: {tbl}", tipo_trg])
    for sp, es_temp in sps:
        nota = "USA TABLA TEMPORAL (CREATE TEMP TABLE ... ON COMMIT DROP)" if es_temp else "Stored Procedure con EXCEPTION WHEN OTHERS"
        filas_obj.append(["Stored Procedure (sp_*)", sp, "PostgreSQL public", nota])
    _estilizar_tabla(
        ws6,
        f"Inventario de Programación Avanzada PostgreSQL ({len(vistas)} Vistas, {len(triggers)} Triggers, {len(sps)} SPs)",
        f"Incluye los {sum(1 for _, t in sps if t)} SPs con tablas temporales, {sum(1 for t, _ in triggers if 'auditoria' in t)} triggers de auditoría y {sum(1 for t, _ in triggers if 'auditoria' not in t)} triggers reactivos/de integridad.",
        ["Tipo de Objeto", "Nombre", "Alcance / Tabla", "Descripción / Clasificación"],
        filas_obj,
    )

    OUTPUT_XLSX.parent.mkdir(parents=True, exist_ok=True)
    wb.save(OUTPUT_XLSX)
    return OUTPUT_XLSX


if __name__ == "__main__":
    salida = generar_excel()
    print(f"[OK] Libro Excel de normalización 3FN y diccionario generado en: {salida}")
