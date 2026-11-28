-- ============================================================================
-- Fase 1/3 (02): Catálogo completo de Vistas SQL (8 vistas vw_*)
-- Sistema de Gestión Clínica (Equipo 01) — PostgreSQL (esquema public, 3FN)
--
-- Nota de diseño:
--   - vw_progreso_clinico utiliza LEFT JOIN LATERAL ordenado por
--     (fecha_registro DESC, id_historial DESC) para evitar duplicados ante
--     empates de marca temporal, y proyecta las llaves id_objetivo, id_paciente
--     e id_terapeuta al final para permitir filtrado seguro en SPs sin JOIN
--     ambiguo por texto.
-- ============================================================================

-- 1. Agenda global de sesiones clínicas
CREATE OR REPLACE VIEW public.vw_agenda_global AS
SELECT
    s.id_sesion,
    s.fecha,
    s.hora_inicio,
    s.hora_fin,
    m.nombre AS modalidad,
    es.nombre AS estado_sesion,
    (t.nombre::text || ' ' || t.apellido_paterno::text) AS terapeuta,
    (p.nombre::text || ' ' || p.apellido_paterno::text) AS paciente
FROM public.sesion s
JOIN public.modalidad_sesion m ON s.id_modalidad = m.id_modalidad
JOIN public.estado_sesion es ON s.id_estado_sesion = es.id_estado_sesion
JOIN public.asignacion_terapeuta_paciente a ON s.id_asignacion = a.id_asignacion
JOIN public.terapeuta t ON a.id_terapeuta = t.id_terapeuta
JOIN public.paciente p ON a.id_paciente = p.id_paciente;

-- 2. Alertas clínicas pendientes de atención
CREATE OR REPLACE VIEW public.vw_alertas_activas AS
SELECT
    a.id_alerta,
    ta.nombre AS tipo_alerta,
    a.descripcion,
    (p.nombre::text || ' ' || p.apellido_paterno::text) AS paciente,
    (t.nombre::text || ' ' || t.apellido_paterno::text) AS terapeuta_notificado,
    a.fecha_generacion
FROM public.alerta a
JOIN public.tipo_alerta ta ON a.id_tipo_alerta = ta.id_tipo_alerta
JOIN public.paciente p ON a.id_paciente = p.id_paciente
JOIN public.terapeuta t ON a.id_terapeuta = t.id_terapeuta
WHERE a.atendida = FALSE
ORDER BY a.fecha_generacion DESC;

-- 3. Asignaciones vigentes terapeuta-paciente
CREATE OR REPLACE VIEW public.vw_asignaciones_vigentes AS
SELECT
    atp.id_asignacion,
    (t.nombre::text || ' ' || t.apellido_paterno::text) AS terapeuta_encargado,
    (p.nombre::text || ' ' || p.apellido_paterno::text) AS paciente_asignado,
    atp.fecha_inicio
FROM public.asignacion_terapeuta_paciente atp
JOIN public.terapeuta t ON atp.id_terapeuta = t.id_terapeuta
JOIN public.paciente p ON atp.id_paciente = p.id_paciente
WHERE atp.id_estado_asignacion = 1
ORDER BY atp.fecha_inicio DESC;

-- 4. Directorio administrativo de pacientes
CREATE OR REPLACE VIEW public.vw_directorio_pacientes AS
SELECT
    p.id_paciente,
    (p.nombre::text || ' ' || p.apellido_paterno::text || ' ' || COALESCE(p.apellido_materno, ''::character varying)::text) AS nombre_completo,
    p.telefono,
    u.correo,
    e.nombre_estado AS estatus_cuenta,
    p.fecha_registro
FROM public.paciente p
JOIN public.usuario u ON p.id_usuario = u.id_usuario
JOIN public.estado_paciente e ON p.id_estado_paciente = e.id_estado_paciente;

-- 5. Directorio profesional de terapeutas con especialidades agregadas
CREATE OR REPLACE VIEW public.vw_directorio_terapeutas AS
SELECT
    t.id_terapeuta,
    (t.nombre::text || ' ' || t.apellido_paterno::text) AS nombre_terapeuta,
    t.cedula_profesional,
    string_agg(e.nombre_especialidad::text, ', '::text) AS especialidades,
    et.nombre_estado AS estatus
FROM public.terapeuta t
JOIN public.estado_terapeuta et ON t.id_estado_terapeuta = et.id_estado_terapeuta
LEFT JOIN public.terapeuta_especialidad te ON t.id_terapeuta = te.id_terapeuta
LEFT JOIN public.especialidad e ON te.id_especialidad = e.id_especialidad
GROUP BY t.id_terapeuta, t.nombre, t.apellido_paterno, t.cedula_profesional, et.nombre_estado;

-- 6. Progreso clínico de objetivos (sin duplicados por empate de timestamp + llaves de propiedad)
CREATE OR REPLACE VIEW public.vw_progreso_clinico AS
SELECT
    (p.nombre::text || ' ' || p.apellido_paterno::text) AS paciente,
    o.nombre AS objetivo_terapeutico,
    eo.nombre AS estado_objetivo,
    h.porcentaje_avance_registrado AS avance_actual,
    h.fecha_registro AS ultima_actualizacion,
    h.comentario,
    o.id_objetivo,
    a.id_paciente,
    a.id_terapeuta
FROM public.objetivo o
JOIN public.estado_objetivo eo ON o.id_estado_objetivo = eo.id_estado_objetivo
JOIN public.plan_terapeutico pt ON o.id_plan = pt.id_plan
JOIN public.asignacion_terapeuta_paciente a ON pt.id_asignacion = a.id_asignacion
JOIN public.paciente p ON a.id_paciente = p.id_paciente
LEFT JOIN LATERAL (
    SELECT
        ho.porcentaje_avance_registrado,
        ho.fecha_registro,
        ho.comentario
    FROM public.historial_objetivo ho
    WHERE ho.id_objetivo = o.id_objetivo
    ORDER BY ho.fecha_registro DESC, ho.id_historial DESC
    LIMIT 1
) h ON TRUE;

-- 7. Reporte de bitácora de auditoría del sistema
CREATE OR REPLACE VIEW public.vw_reporte_auditoria AS
SELECT
    au.id_auditoria,
    au.fecha_hora,
    COALESCE(u.correo, 'Sistema/Anónimo'::character varying) AS usuario_responsable,
    au.accion,
    au.modulo,
    au.nombre_tabla_afectada,
    au.direccion_ip,
    au.resultado
FROM public.auditoria au
LEFT JOIN public.usuario u ON au.id_usuario = u.id_usuario
ORDER BY au.fecha_hora DESC;

-- 8. Resultados numéricos consolidados de instrumentos psicométricos
CREATE OR REPLACE VIEW public.vw_resultados_instrumentos AS
SELECT
    ai.id_aplicacion,
    i.nombre AS instrumento,
    (p.nombre::text || ' ' || p.apellido_paterno::text) AS paciente,
    di.nombre_dimension AS dimension_evaluada,
    ri.puntuacion_bruta,
    ai.fecha_respuesta
FROM public.aplicacion_instrumento ai
JOIN public.instrumento i ON ai.id_instrumento = i.id_instrumento
JOIN public.paciente p ON ai.id_paciente = p.id_paciente
JOIN public.resultado_instrumento ri ON ai.id_aplicacion = ri.id_aplicacion
JOIN public.dimension_instrumento di ON ri.id_dimension = di.id_dimension
ORDER BY ai.fecha_respuesta DESC;
