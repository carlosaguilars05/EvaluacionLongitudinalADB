-- ============================================================================
-- Fase 6 (04): Stored Procedures para Tableros Highcharts, Seguimiento
-- Longitudinal por Paciente y Extracción Anonimizada para el Pipeline ETL.
-- Sistema de Gestión Clínica (Equipo 01) — Regla R1 (Acceso exclusivo vía SP)
-- ============================================================================

-- 1. Distribución de sesiones por estado (Highcharts Tablero Admin)
CREATE OR REPLACE PROCEDURE public.sp_tablero_sesiones_por_estado(
    INOUT p_cursor refcursor,
    OUT p_mensaje character varying
)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_cursor FOR
        SELECT es.nombre AS estado_sesion, COUNT(s.id_sesion) AS total
        FROM public.estado_sesion es
        LEFT JOIN public.sesion s ON es.id_estado_sesion = s.id_estado_sesion
        GROUP BY es.id_estado_sesion, es.nombre
        ORDER BY es.id_estado_sesion ASC;

    p_mensaje := 'Distribución de sesiones por estado calculada.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en sp_tablero_sesiones_por_estado: ' || SQLERRM;
END;
$$;
ALTER PROCEDURE public.sp_tablero_sesiones_por_estado(INOUT p_cursor refcursor, OUT p_mensaje character varying) OWNER TO usuario;

-- 2. Tendencia mensual de sesiones (Completadas / Programadas / Canceladas)
CREATE OR REPLACE PROCEDURE public.sp_tablero_tendencia_mensual_sesiones(
    INOUT p_cursor refcursor,
    OUT p_mensaje character varying
)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_cursor FOR
        SELECT
            TO_CHAR(fecha, 'YYYY-MM') AS mes,
            COUNT(CASE WHEN id_estado_sesion = 2 THEN 1 END) AS completadas,
            COUNT(CASE WHEN id_estado_sesion = 1 THEN 1 END) AS programadas,
            COUNT(CASE WHEN id_estado_sesion = 3 THEN 1 END) AS canceladas
        FROM public.sesion
        GROUP BY TO_CHAR(fecha, 'YYYY-MM')
        ORDER BY mes ASC;

    p_mensaje := 'Tendencia mensual de sesiones calculada.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en sp_tablero_tendencia_mensual_sesiones: ' || SQLERRM;
END;
$$;
ALTER PROCEDURE public.sp_tablero_tendencia_mensual_sesiones(INOUT p_cursor refcursor, OUT p_mensaje character varying) OWNER TO usuario;

-- 3. Distribución de alertas clínicas por tipo (Pendientes vs Atendidas)
CREATE OR REPLACE PROCEDURE public.sp_tablero_alertas_por_tipo(
    INOUT p_cursor refcursor,
    OUT p_mensaje character varying
)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_cursor FOR
        SELECT
            ta.nombre AS tipo_alerta,
            COUNT(CASE WHEN a.atendida = FALSE THEN 1 END) AS pendientes,
            COUNT(CASE WHEN a.atendida = TRUE THEN 1 END) AS atendidas
        FROM public.tipo_alerta ta
        LEFT JOIN public.alerta a ON ta.id_tipo_alerta = a.id_tipo_alerta
        GROUP BY ta.id_tipo_alerta, ta.nombre
        ORDER BY (COUNT(a.id_alerta)) DESC, ta.nombre ASC;

    p_mensaje := 'Distribución de alertas por tipo calculada.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en sp_tablero_alertas_por_tipo: ' || SQLERRM;
END;
$$;
ALTER PROCEDURE public.sp_tablero_alertas_por_tipo(INOUT p_cursor refcursor, OUT p_mensaje character varying) OWNER TO usuario;

-- 4. Serie longitudinal de puntuaciones psicométricas de un paciente (Highcharts Terapeuta)
CREATE OR REPLACE PROCEDURE public.sp_seguimiento_instrumentos_paciente(
    IN p_id_paciente integer,
    INOUT p_cursor refcursor,
    OUT p_mensaje character varying
)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_cursor FOR
        SELECT
            TO_CHAR(ai.fecha_respuesta, 'YYYY-MM-DD') AS fecha,
            i.nombre AS instrumento,
            di.nombre_dimension AS dimension_evaluada,
            ri.puntuacion_bruta
        FROM public.aplicacion_instrumento ai
        JOIN public.instrumento i ON ai.id_instrumento = i.id_instrumento
        JOIN public.resultado_instrumento ri ON ai.id_aplicacion = ri.id_aplicacion
        JOIN public.dimension_instrumento di ON ri.id_dimension = di.id_dimension
        WHERE ai.id_paciente = p_id_paciente
          AND ai.fecha_respuesta IS NOT NULL
        ORDER BY ai.fecha_respuesta ASC, i.id_instrumento ASC, di.id_dimension ASC;

    p_mensaje := 'Serie longitudinal de instrumentos recuperada para el paciente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en sp_seguimiento_instrumentos_paciente: ' || SQLERRM;
END;
$$;
ALTER PROCEDURE public.sp_seguimiento_instrumentos_paciente(IN p_id_paciente integer, INOUT p_cursor refcursor, OUT p_mensaje character varying) OWNER TO usuario;

-- 5. Avance porcentual de objetivos terapéuticos de un paciente (Highcharts Terapeuta)
CREATE OR REPLACE PROCEDURE public.sp_seguimiento_objetivos_paciente(
    IN p_id_paciente integer,
    INOUT p_cursor refcursor,
    OUT p_mensaje character varying
)
LANGUAGE plpgsql
AS $$
BEGIN
    OPEN p_cursor FOR
        WITH ultimo_hist AS (
            SELECT DISTINCT ON (id_objetivo)
                id_objetivo,
                porcentaje_avance_registrado
            FROM public.historial_objetivo
            ORDER BY id_objetivo, fecha_registro DESC, id_historial DESC
        )
        SELECT
            pt.id_plan,
            o.nombre AS objetivo,
            eo.nombre AS estado_objetivo,
            COALESCE(uh.porcentaje_avance_registrado, 0.00) AS avance_actual
        FROM public.objetivo o
        JOIN public.estado_objetivo eo ON o.id_estado_objetivo = eo.id_estado_objetivo
        JOIN public.plan_terapeutico pt ON o.id_plan = pt.id_plan
        JOIN public.asignacion_terapeuta_paciente a ON pt.id_asignacion = a.id_asignacion
        LEFT JOIN ultimo_hist uh ON o.id_objetivo = uh.id_objetivo
        WHERE a.id_paciente = p_id_paciente
        ORDER BY pt.id_plan ASC, o.id_objetivo ASC;

    p_mensaje := 'Avance de objetivos del paciente recuperado.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en sp_seguimiento_objetivos_paciente: ' || SQLERRM;
END;
$$;
ALTER PROCEDURE public.sp_seguimiento_objetivos_paciente(IN p_id_paciente integer, INOUT p_cursor refcursor, OUT p_mensaje character varying) OWNER TO usuario;

-- 6. [SP Temporal #5] Extracción consolidada sin PII para el Pipeline ETL
CREATE OR REPLACE PROCEDURE public.sp_etl_extraer_pacientes_anonimizados(
    INOUT p_cursor refcursor,
    OUT p_mensaje character varying
)
LANGUAGE plpgsql
AS $$
BEGIN
    DROP TABLE IF EXISTS pg_temp.tmp_etl_cohorte;

    CREATE TEMP TABLE tmp_etl_cohorte (
        id_paciente integer,
        edad_anios integer,
        sexo character varying(20),
        estatus_paciente character varying(50),
        total_sesiones integer,
        sesiones_completadas integer,
        sesiones_canceladas integer,
        promedio_instrumentos numeric(10,2),
        objetivos_totales integer,
        objetivos_logrados integer
    ) ON COMMIT DROP;

    INSERT INTO tmp_etl_cohorte
    WITH ses_stats AS (
        SELECT
            a.id_paciente,
            COUNT(s.id_sesion) AS total_sesiones,
            COUNT(CASE WHEN s.id_estado_sesion = 2 THEN 1 END) AS completadas,
            COUNT(CASE WHEN s.id_estado_sesion = 3 THEN 1 END) AS canceladas
        FROM public.asignacion_terapeuta_paciente a
        LEFT JOIN public.sesion s ON a.id_asignacion = s.id_asignacion
        GROUP BY a.id_paciente
    ),
    inst_stats AS (
        SELECT
            ai.id_paciente,
            ROUND(AVG(ri.puntuacion_bruta), 2) AS prom_inst
        FROM public.aplicacion_instrumento ai
        JOIN public.resultado_instrumento ri ON ai.id_aplicacion = ri.id_aplicacion
        GROUP BY ai.id_paciente
    ),
    obj_stats AS (
        SELECT
            a.id_paciente,
            COUNT(o.id_objetivo) AS total_obj,
            COUNT(CASE WHEN o.id_estado_objetivo = 2 THEN 1 END) AS logrados
        FROM public.asignacion_terapeuta_paciente a
        JOIN public.plan_terapeutico pt ON a.id_asignacion = pt.id_asignacion
        LEFT JOIN public.objetivo o ON pt.id_plan = o.id_plan
        GROUP BY a.id_paciente
    )
    SELECT
        p.id_paciente,
        EXTRACT(YEAR FROM AGE(CURRENT_DATE, p.fecha_nacimiento))::integer AS edad_anios,
        p.sexo,
        ep.nombre_estado AS estatus_paciente,
        COALESCE(ss.total_sesiones, 0),
        COALESCE(ss.completadas, 0),
        COALESCE(ss.canceladas, 0),
        ist.prom_inst,
        COALESCE(os.total_obj, 0),
        COALESCE(os.logrados, 0)
    FROM public.paciente p
    JOIN public.estado_paciente ep ON p.id_estado_paciente = ep.id_estado_paciente
    LEFT JOIN ses_stats ss ON p.id_paciente = ss.id_paciente
    LEFT JOIN inst_stats ist ON p.id_paciente = ist.id_paciente
    LEFT JOIN obj_stats os ON p.id_paciente = os.id_paciente;

    OPEN p_cursor FOR
        SELECT
            id_paciente,
            edad_anios,
            sexo,
            estatus_paciente,
            total_sesiones,
            sesiones_completadas,
            sesiones_canceladas,
            promedio_instrumentos,
            objetivos_totales,
            objetivos_logrados
        FROM tmp_etl_cohorte
        ORDER BY id_paciente ASC;

    p_mensaje := 'Extracción ETL anonimizada generada mediante tabla temporal.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en sp_etl_extraer_pacientes_anonimizados: ' || SQLERRM;
END;
$$;
ALTER PROCEDURE public.sp_etl_extraer_pacientes_anonimizados(INOUT p_cursor refcursor, OUT p_mensaje character varying) OWNER TO usuario;
