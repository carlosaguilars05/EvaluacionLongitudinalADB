-- ============================================================================

-- Fase 1 (04): Stored Procedures Base (CRUD, Catálogos y Agenda Inicial)

-- Incluye los 30 SPs base con manejo de excepciones EXCEPTION WHEN OTHERS

-- garantizando 78/78 SPs documentados y versionados en sql/ (Regla R1/R6).

-- Sistema de Gestión Clínica (Equipo 01)

-- ============================================================================


-- 1. sp_actualizar_paciente
CREATE OR REPLACE PROCEDURE public.sp_actualizar_paciente(IN p_id_paciente integer, IN p_telefono character varying, IN p_nombre character varying, IN p_ap_pat character varying, IN p_ap_mat character varying, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    UPDATE paciente
    SET telefono = p_telefono, nombre = p_nombre, 
        apellido_paterno = p_ap_pat, apellido_materno = p_ap_mat
    WHERE id_paciente = p_id_paciente;
    
    p_mensaje := 'Datos del paciente actualizados correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al actualizar paciente: ' || SQLERRM;
END;
$procedure$;

-- 2. sp_actualizar_terapeuta
CREATE OR REPLACE PROCEDURE public.sp_actualizar_terapeuta(IN p_id_terapeuta integer, IN p_nombre character varying, IN p_ap_pat character varying, IN p_ap_mat character varying, IN p_cedula character varying, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    UPDATE terapeuta
    SET nombre = p_nombre, apellido_paterno = p_ap_pat, 
        apellido_materno = p_ap_mat, cedula_profesional = p_cedula
    WHERE id_terapeuta = p_id_terapeuta;
    
    p_mensaje := 'Datos del terapeuta actualizados correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al actualizar terapeuta: ' || SQLERRM;
END;
$procedure$;

-- 3. sp_agendar_sesion
CREATE OR REPLACE PROCEDURE public.sp_agendar_sesion(IN p_id_asignacion integer, IN p_id_modalidad integer, IN p_fecha date, IN p_hora_inicio time without time zone, IN p_hora_fin time without time zone, OUT p_id_nueva_sesion integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
DECLARE
    v_id_terapeuta INT;
    v_conflictos INT;
BEGIN
    -- 1. Identificar al terapeuta a partir de la asignación
    SELECT id_terapeuta INTO v_id_terapeuta
    FROM asignacion_terapeuta_paciente
    WHERE id_asignacion = p_id_asignacion;

    -- 2. Contar si el terapeuta ya tiene sesiones que choquen en horario
    SELECT COUNT(*) INTO v_conflictos
    FROM sesion s
    JOIN asignacion_terapeuta_paciente a ON s.id_asignacion = a.id_asignacion
    WHERE a.id_terapeuta = v_id_terapeuta
      AND s.fecha = p_fecha
      AND s.id_estado_sesion = 1 
      AND (p_hora_inicio < s.hora_fin AND p_hora_fin > s.hora_inicio);

    -- 3. Decidir si insertamos o bloqueamos la acción
    IF v_conflictos > 0 THEN
        p_id_nueva_sesion := NULL;
        p_mensaje := 'Bloqueo del sistema: El terapeuta ya tiene una sesión en ese horario.';
    ELSE
        -- No hay conflicto, procedemos con el registro normal
        INSERT INTO sesion (id_asignacion, id_estado_sesion, id_modalidad, fecha, hora_inicio, hora_fin)
        VALUES (p_id_asignacion, 1, p_id_modalidad, p_fecha, p_hora_inicio, p_hora_fin)
        RETURNING id_sesion INTO p_id_nueva_sesion;

        p_mensaje := 'Sesión agendada exitosamente.';
    END IF;

EXCEPTION
    WHEN OTHERS THEN
        p_id_nueva_sesion := NULL;
        p_mensaje := 'Error al agendar sesión: ' || SQLERRM;
END;
$procedure$;

-- 4. sp_asignar_terapeuta_paciente
CREATE OR REPLACE PROCEDURE public.sp_asignar_terapeuta_paciente(IN p_id_terapeuta integer, IN p_id_paciente integer, IN p_asignado_por integer, OUT p_id_asignacion integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    INSERT INTO asignacion_terapeuta_paciente (id_terapeuta, id_paciente, id_estado_asignacion, fecha_inicio, asignado_por)
    VALUES (p_id_terapeuta, p_id_paciente, 1, CURRENT_DATE, p_asignado_por)
    RETURNING id_asignacion INTO p_id_asignacion;
    
    p_mensaje := 'Asignación creada correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_id_asignacion := NULL;
        p_mensaje := 'Error en asignación: ' || SQLERRM;
END;
$procedure$;

-- 5. sp_cancelar_sesion
CREATE OR REPLACE PROCEDURE public.sp_cancelar_sesion(IN p_id_sesion integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    -- Cambiamos el estado de la sesión a Cancelada (Asumiendo que es el id_estado_sesion = 3)
    UPDATE sesion
    SET id_estado_sesion = 3
    WHERE id_sesion = p_id_sesion;

    p_mensaje := 'Sesión cancelada exitosamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al cancelar la sesión: ' || SQLERRM;
END;
$procedure$;

-- 6. sp_completar_sesion
CREATE OR REPLACE PROCEDURE public.sp_completar_sesion(IN p_id_sesion integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    UPDATE sesion SET id_estado_sesion = 2 WHERE id_sesion = p_id_sesion;
    p_mensaje := 'Sesión marcada como completada.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al completar sesión: ' || SQLERRM;
END;
$procedure$;

-- 7. sp_consultar_agenda_global
CREATE OR REPLACE PROCEDURE public.sp_consultar_agenda_global(INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR 
        SELECT id_sesion, fecha, hora_inicio, hora_fin, modalidad, estado_sesion, terapeuta, paciente 
        FROM vw_agenda_global 
        ORDER BY fecha DESC, hora_inicio DESC;
        
    p_mensaje := 'Agenda recuperada exitosamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al recuperar agenda: ' || SQLERRM;
END;
$procedure$;

-- 8. sp_consultar_agenda_terapeuta
CREATE OR REPLACE PROCEDURE public.sp_consultar_agenda_terapeuta(IN p_id_terapeuta integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR 
        -- Reutilizamos tu vista perfecta, pero la filtramos por tu ID
        SELECT v.id_sesion, v.fecha, v.hora_inicio, v.hora_fin, v.modalidad, v.estado_sesion, v.terapeuta, v.paciente 
        FROM vw_agenda_global v
        JOIN sesion s ON v.id_sesion = s.id_sesion
        JOIN asignacion_terapeuta_paciente a ON s.id_asignacion = a.id_asignacion
        WHERE a.id_terapeuta = p_id_terapeuta
        ORDER BY v.fecha DESC, v.hora_inicio DESC;
        
    p_mensaje := 'Agenda del terapeuta recuperada exitosamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al recuperar agenda: ' || SQLERRM;
END;
$procedure$;

-- 9. sp_consultar_asignaciones_vigentes
CREATE OR REPLACE PROCEDURE public.sp_consultar_asignaciones_vigentes(INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_asignacion, terapeuta_encargado, paciente_asignado, fecha_inicio
        FROM vw_asignaciones_vigentes;
        
    p_mensaje := 'Asignaciones recuperadas exitosamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al recuperar asignaciones: ' || SQLERRM;
END;
$procedure$;

-- 10. sp_consultar_especialidades
CREATE OR REPLACE PROCEDURE public.sp_consultar_especialidades(INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_especialidad, nombre_especialidad
        FROM especialidad
        ORDER BY nombre_especialidad ASC;
        
    p_mensaje := 'Catálogo de especialidades recuperado.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al consultar catálogo: ' || SQLERRM;
END;
$procedure$;

-- 11. sp_consultar_historial_objetivos
CREATE OR REPLACE PROCEDURE public.sp_consultar_historial_objetivos(IN p_id_objetivo integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT porcentaje_avance_registrado, fecha_registro, comentario
        FROM historial_objetivo
        WHERE id_objetivo = p_id_objetivo
        ORDER BY fecha_registro DESC;
        
    p_mensaje := 'Historial recuperado correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al consultar historial: ' || SQLERRM;
END;
$procedure$;

-- 12. sp_consultar_mis_pacientes (con bloque EXCEPTION WHEN OTHERS)
CREATE OR REPLACE PROCEDURE public.sp_consultar_mis_pacientes(IN p_id_terapeuta integer, INOUT p_cursor refcursor)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT DISTINCT
               p.id_paciente,
               p.nombre,
               p.apellido_paterno,
               p.apellido_materno,
               p.fecha_nacimiento,
               p.sexo,
               p.telefono
        FROM public.paciente p
        JOIN public.asignacion_terapeuta_paciente a ON p.id_paciente = a.id_paciente
        WHERE a.id_terapeuta = p_id_terapeuta
          AND a.id_estado_asignacion = 1
          AND p.id_estado_paciente = 1
        ORDER BY p.nombre ASC;
EXCEPTION
    WHEN OTHERS THEN
        OPEN p_cursor FOR
            SELECT NULL::integer, NULL::varchar, NULL::varchar, NULL::varchar, NULL::date, NULL::varchar, NULL::varchar
            WHERE FALSE;
END;
$procedure$;

-- 13. sp_consultar_paciente_usuario (con bloque EXCEPTION WHEN OTHERS)
CREATE OR REPLACE PROCEDURE public.sp_consultar_paciente_usuario(IN p_id_usuario integer, OUT p_id_paciente integer)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    SELECT id_paciente INTO p_id_paciente
    FROM public.paciente
    WHERE id_usuario = p_id_usuario;
EXCEPTION
    WHEN OTHERS THEN
        p_id_paciente := NULL;
END;
$procedure$;

-- 14. sp_consultar_pacientes
CREATE OR REPLACE PROCEDURE public.sp_consultar_pacientes(IN p_id_estado integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_paciente, nombre, apellido_paterno, apellido_materno, telefono
        FROM paciente
        WHERE id_estado_paciente = p_id_estado;
        
    p_mensaje := 'Consulta de pacientes ejecutada correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en la consulta: ' || SQLERRM;
END;
$procedure$;

-- 15. sp_consultar_sesiones_paciente
CREATE OR REPLACE PROCEDURE public.sp_consultar_sesiones_paciente(IN p_id_paciente integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT s.id_sesion, s.fecha, s.hora_inicio, s.hora_fin, m.nombre AS modalidad,
               t.nombre || ' ' || t.apellido_paterno AS terapeuta_nombre
        FROM sesion s
        JOIN asignacion_terapeuta_paciente a ON s.id_asignacion = a.id_asignacion
        JOIN terapeuta t ON a.id_terapeuta = t.id_terapeuta
        JOIN modalidad_sesion m ON s.id_modalidad = m.id_modalidad
        WHERE a.id_paciente = p_id_paciente AND s.id_estado_sesion = 1
        ORDER BY s.fecha ASC, s.hora_inicio ASC;
        
    p_mensaje := 'Sesiones del paciente recuperadas correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al consultar sesiones del paciente: ' || SQLERRM;
END;
$procedure$;

-- 16. sp_consultar_terapeuta_usuario (con bloque EXCEPTION WHEN OTHERS)
CREATE OR REPLACE PROCEDURE public.sp_consultar_terapeuta_usuario(IN p_id_usuario integer, OUT p_id_terapeuta integer)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    SELECT id_terapeuta INTO p_id_terapeuta
    FROM public.terapeuta
    WHERE id_usuario = p_id_usuario;
EXCEPTION
    WHEN OTHERS THEN
        p_id_terapeuta := NULL;
END;
$procedure$;

-- 17. sp_consultar_terapeutas
CREATE OR REPLACE PROCEDURE public.sp_consultar_terapeutas(IN p_id_estado integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_terapeuta, nombre, apellido_paterno, apellido_materno, cedula_profesional
        FROM terapeuta
        WHERE id_estado_terapeuta = p_id_estado
        ORDER BY apellido_paterno ASC;
        
    p_mensaje := 'Consulta de terapeutas ejecutada correctamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en la consulta: ' || SQLERRM;
END;
$procedure$;

-- 18. sp_consultar_usuario_login
CREATE OR REPLACE PROCEDURE public.sp_consultar_usuario_login(IN p_correo character varying, OUT p_id_usuario integer, OUT p_id_rol integer, OUT p_password character varying, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    SELECT id_usuario, id_rol, password_hash
    INTO p_id_usuario, p_id_rol, p_password
    FROM usuario
    WHERE correo = p_correo;

    IF p_id_usuario IS NOT NULL THEN
        p_mensaje := 'Usuario encontrado.';
    ELSE
        p_mensaje := 'El correo no existe en el sistema.';
    END IF;
EXCEPTION
    WHEN OTHERS THEN
        p_id_usuario := NULL;
        p_mensaje := 'Error de base de datos: ' || SQLERRM;
END;
$procedure$;

-- 19. sp_dar_baja_paciente
CREATE OR REPLACE PROCEDURE public.sp_dar_baja_paciente(IN p_id_paciente integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
DECLARE
    v_id_usuario INT;
BEGIN
    SELECT id_usuario INTO v_id_usuario FROM paciente WHERE id_paciente = p_id_paciente;

    UPDATE paciente SET id_estado_paciente = 2 WHERE id_paciente = p_id_paciente;
    UPDATE usuario SET id_estado_usuario = 2 WHERE id_usuario = v_id_usuario;
    
    p_mensaje := 'Paciente dado de baja lógicamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en baja lógica: ' || SQLERRM;
END;
$procedure$;

-- 20. sp_dar_baja_terapeuta
CREATE OR REPLACE PROCEDURE public.sp_dar_baja_terapeuta(IN p_id_terapeuta integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
DECLARE
    v_id_usuario INT;
BEGIN
    SELECT id_usuario INTO v_id_usuario FROM terapeuta WHERE id_terapeuta = p_id_terapeuta;

    UPDATE terapeuta SET id_estado_terapeuta = 3 WHERE id_terapeuta = p_id_terapeuta;
    
    UPDATE usuario SET id_estado_usuario = 2 WHERE id_usuario = v_id_usuario;
    
    p_mensaje := 'Terapeuta dado de baja lógicamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en baja lógica: ' || SQLERRM;
END;
$procedure$;

-- 21. sp_dashboard_metricas
CREATE OR REPLACE PROCEDURE public.sp_dashboard_metricas(IN p_id_estado integer, OUT p_total_pacientes integer, OUT p_total_terapeutas integer, OUT p_sesiones_hoy integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    SELECT COUNT(*) INTO p_total_pacientes FROM paciente WHERE id_estado_paciente = p_id_estado;
    SELECT COUNT(*) INTO p_total_terapeutas FROM terapeuta WHERE id_estado_terapeuta = p_id_estado;
    SELECT COUNT(*) INTO p_sesiones_hoy FROM sesion WHERE fecha = CURRENT_DATE AND id_estado_sesion = p_id_estado;
    
    p_mensaje := 'Métricas calculadas correctamente para el Dashboard.';
EXCEPTION
    WHEN OTHERS THEN
        p_total_pacientes := 0; p_total_terapeutas := 0; p_sesiones_hoy := 0;
        p_mensaje := 'Error al calcular métricas: ' || SQLERRM;
END;
$procedure$;

-- 22. sp_listar_pacientes_sin_asignar
CREATE OR REPLACE PROCEDURE public.sp_listar_pacientes_sin_asignar(INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_paciente, nombre || ' ' || apellido_paterno || ' ' || COALESCE(apellido_materno, '') AS nombre_completo
        FROM paciente
        WHERE id_estado_paciente = 1 
        AND id_paciente NOT IN (
            SELECT id_paciente FROM asignacion_terapeuta_paciente WHERE id_estado_asignacion = 1
        )
        ORDER BY nombre ASC;
        
    p_mensaje := 'Lista de pacientes sin asignar recuperada.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al consultar pacientes sin asignar: ' || SQLERRM;
END;
$procedure$;

-- 23. sp_obtener_modalidades (con bloque EXCEPTION WHEN OTHERS)
CREATE OR REPLACE PROCEDURE public.sp_obtener_modalidades(INOUT p_cursor refcursor)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_modalidad, nombre
        FROM public.modalidad_sesion
        ORDER BY id_modalidad ASC;
EXCEPTION
    WHEN OTHERS THEN
        OPEN p_cursor FOR SELECT NULL::integer, NULL::varchar WHERE FALSE;
END;
$procedure$;

-- 24. sp_obtener_paciente_por_id
CREATE OR REPLACE PROCEDURE public.sp_obtener_paciente_por_id(IN p_id_paciente integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_paciente, nombre, apellido_paterno, apellido_materno, fecha_nacimiento, sexo, telefono
        FROM paciente
        WHERE id_paciente = p_id_paciente;
        
    p_mensaje := 'Paciente recuperado exitosamente para edición.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al recuperar el paciente: ' || SQLERRM;
END;
$procedure$;

-- 25. sp_obtener_terapeuta_por_id
CREATE OR REPLACE PROCEDURE public.sp_obtener_terapeuta_por_id(IN p_id_terapeuta integer, INOUT p_cursor refcursor, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    OPEN p_cursor FOR
        SELECT id_terapeuta, nombre, apellido_paterno, apellido_materno, cedula_profesional
        FROM terapeuta
        WHERE id_terapeuta = p_id_terapeuta;
        
    p_mensaje := 'Terapeuta recuperado exitosamente para edición.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al recuperar el terapeuta: ' || SQLERRM;
END;
$procedure$;

-- 26. sp_obtener_usuario_login
CREATE OR REPLACE PROCEDURE public.sp_obtener_usuario_login(IN p_correo character varying, OUT p_id_usuario integer, OUT p_id_rol integer, OUT p_hash character varying, OUT p_id_estado integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    SELECT id_usuario, id_rol, password_hash, id_estado_usuario
    INTO p_id_usuario, p_id_rol, p_hash, p_id_estado
    FROM usuario
    WHERE correo = p_correo;

    IF FOUND THEN
        p_mensaje := 'Usuario encontrado.';
    ELSE
        p_mensaje := 'El correo no existe en el sistema.';
    END IF;
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error en la base de datos: ' || SQLERRM;
END;
$procedure$;

-- 27. sp_registrar_avance_objetivo
CREATE OR REPLACE PROCEDURE public.sp_registrar_avance_objetivo(IN p_id_objetivo integer, IN p_porcentaje numeric, IN p_comentario text, IN p_registrado_por integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    INSERT INTO historial_objetivo (id_objetivo, porcentaje_avance_registrado, comentario, registrado_por)
    VALUES (p_id_objetivo, p_porcentaje, p_comentario, p_registrado_por);
    
    IF p_porcentaje = 100.00 THEN
        UPDATE objetivo SET id_estado_objetivo = 2 WHERE id_objetivo = p_id_objetivo;
    END IF;
    
    p_mensaje := 'Avance registrado con éxito.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al registrar avance: ' || SQLERRM;
END;
$procedure$;

-- 28. sp_registrar_paciente
CREATE OR REPLACE PROCEDURE public.sp_registrar_paciente(IN p_correo character varying, IN p_password_hash character varying, IN p_nombre character varying, IN p_ap_pat character varying, IN p_ap_mat character varying, IN p_fecha_nac date, IN p_sexo character varying, IN p_telefono character varying, OUT p_id_nuevo integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
DECLARE
    v_id_usuario INT;
BEGIN
    -- Verificamos si el correo ya existe en la tabla usuario
    SELECT id_usuario INTO v_id_usuario FROM usuario WHERE correo = p_correo;

    IF v_id_usuario IS NOT NULL THEN
        -- Si ya existe, reactivamos al usuario y su perfil de paciente actualizando sus datos
        UPDATE usuario SET id_estado_usuario = 1, password_hash = p_password_hash 
        WHERE id_usuario = v_id_usuario;

        UPDATE paciente 
        SET id_estado_paciente = 1,
            nombre = p_nombre,
            apellido_paterno = p_ap_pat,
            apellido_materno = p_ap_mat,
            fecha_nacimiento = p_fecha_nac,
            sexo = p_sexo,
            telefono = p_telefono
        WHERE id_usuario = v_id_usuario
        RETURNING id_paciente INTO p_id_nuevo;

        p_mensaje := 'Paciente existente reactivado y actualizado exitosamente.';
    ELSE
        -- Si es un correo nuevo, hacemos el registro normal
        INSERT INTO usuario (id_rol, id_estado_usuario, correo, password_hash)
        VALUES (3, 1, p_correo, p_password_hash)
        RETURNING id_usuario INTO v_id_usuario;

        INSERT INTO paciente (id_usuario, id_estado_paciente, nombre, apellido_paterno, apellido_materno, fecha_nacimiento, sexo, telefono)
        VALUES (v_id_usuario, 1, p_nombre, p_ap_pat, p_ap_mat, p_fecha_nac, p_sexo, p_telefono)
        RETURNING id_paciente INTO p_id_nuevo;

        p_mensaje := 'Paciente registrado exitosamente.';
    END IF;
EXCEPTION
    WHEN OTHERS THEN
        p_id_nuevo := NULL;
        p_mensaje := 'Error al registrar paciente: ' || SQLERRM;
END;
$procedure$;

-- 29. sp_registrar_terapeuta
CREATE OR REPLACE PROCEDURE public.sp_registrar_terapeuta(IN p_correo character varying, IN p_password_hash character varying, IN p_nombre character varying, IN p_ap_pat character varying, IN p_ap_mat character varying, IN p_cedula character varying, OUT p_id_nuevo integer, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
DECLARE
    v_id_usuario INT;
BEGIN
    SELECT id_usuario INTO v_id_usuario FROM usuario WHERE correo = p_correo;

    IF v_id_usuario IS NOT NULL THEN
        UPDATE usuario SET id_estado_usuario = 1, password_hash = p_password_hash 
        WHERE id_usuario = v_id_usuario;

        UPDATE terapeuta 
        SET id_estado_terapeuta = 1,
            nombre = p_nombre,
            apellido_paterno = p_ap_pat,
            apellido_materno = p_ap_mat,
            cedula_profesional = p_cedula
        WHERE id_usuario = v_id_usuario
        RETURNING id_terapeuta INTO p_id_nuevo;

        p_mensaje := 'Terapeuta reactivado y actualizado exitosamente.';
    ELSE
        INSERT INTO usuario (id_rol, id_estado_usuario, correo, password_hash)
        VALUES (2, 1, p_correo, p_password_hash)
        RETURNING id_usuario INTO v_id_usuario;

        INSERT INTO terapeuta (id_usuario, id_estado_terapeuta, nombre, apellido_paterno, apellido_materno, cedula_profesional)
        VALUES (v_id_usuario, 1, p_nombre, p_ap_pat, p_ap_mat, p_cedula)
        RETURNING id_terapeuta INTO p_id_nuevo;

        p_mensaje := 'Terapeuta registrado exitosamente.';
    END IF;
EXCEPTION
    WHEN OTHERS THEN
        p_id_nuevo := NULL;
        p_mensaje := 'Error al registrar terapeuta: ' || SQLERRM;
END;
$procedure$;

-- 30. sp_reprogramar_sesion
CREATE OR REPLACE PROCEDURE public.sp_reprogramar_sesion(IN p_id_sesion integer, IN p_nueva_fecha date, IN p_nueva_hora_inicio time without time zone, IN p_nueva_hora_fin time without time zone, OUT p_mensaje character varying)
 LANGUAGE plpgsql
AS $procedure$
BEGIN
    UPDATE sesion
    SET fecha = p_nueva_fecha, 
        hora_inicio = p_nueva_hora_inicio, 
        hora_fin = p_nueva_hora_fin
    WHERE id_sesion = p_id_sesion;
    
    p_mensaje := 'La sesión fue reprogramada exitosamente.';
EXCEPTION
    WHEN OTHERS THEN
        p_mensaje := 'Error al reprogramar la sesión: ' || SQLERRM;
END;
$procedure$;
