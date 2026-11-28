"""
Pruebas de CRUD vía Stored Procedures, Baja Lógica (R3), Integridad de Agenda,
Generación SOAP, Highcharts Jinja2 y Reportes Descargables (CSV, Excel y PDF).
Todas las mutaciones directas en PostgreSQL se revierten con rollback() al finalizar cada test.
"""

from __future__ import annotations

from werkzeug.security import generate_password_hash

import clinica_soap


def test_crud_y_baja_logica_paciente_via_sp_con_rollback(pg_conn):
    """Prueba ciclo completo registrar -> leer -> actualizar -> baja lógica de paciente sin DELETE físico."""
    pw_hash = generate_password_hash("PruebaClinica2026!")

    with pg_conn.cursor() as cur:
        cur.execute("CALL sp_establecer_contexto_auditoria(%s, %s, NULL)", (1, "127.0.0.1"))
        cur.execute(
            "CALL sp_registrar_paciente(%s, %s, %s, %s, %s, %s, %s, %s, NULL, NULL)",
            (
                "pytest.paciente.temporal@clinica.com",
                pw_hash,
                "Paciente",
                "Prueba",
                "Automatizada",
                "1998-05-14",
                "F",
                "8110001122",
            ),
        )
        id_nuevo, msg_alta = cur.fetchone()
        assert id_nuevo is not None, f"Falló sp_registrar_paciente: {msg_alta}"

        cur.execute("CALL sp_obtener_paciente_por_id(%s, 'cur_p_id', NULL)", (id_nuevo,))
        cur.execute("FETCH ALL FROM cur_p_id")
        fila = cur.fetchone()
        assert fila is not None
        assert fila[0] == id_nuevo
        assert fila[1] == "Paciente"

        cur.execute(
            "CALL sp_actualizar_paciente(%s, %s, %s, %s, %s, NULL)",
            (id_nuevo, "8119998877", "Paciente", "Prueba", "Actualizada"),
        )
        (msg_upd,) = cur.fetchone()
        assert msg_upd

        cur.execute("CALL sp_dar_baja_paciente(%s, NULL)", (id_nuevo,))
        (msg_baja,) = cur.fetchone()
        assert msg_baja

        # Baja lógica: desaparece de activos (1) pero permanece en estado baja lógica (2)
        cur.execute("CALL sp_consultar_pacientes(1, 'cur_p_activos', NULL)")
        cur.execute("FETCH ALL FROM cur_p_activos")
        ids_activos = {r[0] for r in cur.fetchall()}
        assert id_nuevo not in ids_activos

        cur.execute("CALL sp_consultar_pacientes(2, 'cur_p_baja', NULL)")
        cur.execute("FETCH ALL FROM cur_p_baja")
        ids_baja = {r[0] for r in cur.fetchall()}
        assert id_nuevo in ids_baja


def test_crud_y_baja_logica_terapeuta_via_sp_con_rollback(pg_conn):
    """Prueba ciclo completo registrar -> leer -> actualizar -> baja lógica de terapeuta."""
    pw_hash = generate_password_hash("TerapeutaTest2026!")

    with pg_conn.cursor() as cur:
        cur.execute("CALL sp_establecer_contexto_auditoria(%s, %s, NULL)", (1, "127.0.0.1"))
        cur.execute(
            "CALL sp_registrar_terapeuta(%s, %s, %s, %s, %s, %s, NULL, NULL)",
            (
                "pytest.terapeuta.temporal@clinica.com",
                pw_hash,
                "Elena",
                "Prueba",
                "Clinica",
                "CED-PYTEST-999",
            ),
        )
        id_nuevo, msg_alta = cur.fetchone()
        assert id_nuevo is not None, f"Falló sp_registrar_terapeuta: {msg_alta}"

        cur.execute(
            "CALL sp_actualizar_terapeuta(%s, %s, %s, %s, %s, NULL)",
            (id_nuevo, "Elena", "Prueba", "Editada", "CED-PYTEST-999"),
        )
        (msg_upd,) = cur.fetchone()
        assert msg_upd

        cur.execute("CALL sp_dar_baja_terapeuta(%s, NULL)", (id_nuevo,))
        (msg_baja,) = cur.fetchone()
        assert msg_baja

        cur.execute("CALL sp_consultar_terapeutas(1, 'cur_t_activos', NULL)")
        cur.execute("FETCH ALL FROM cur_t_activos")
        assert id_nuevo not in {r[0] for r in cur.fetchall()}


def test_integridad_agenda_horario_invalido_y_empalme(pg_conn):
    """
    Valida que sp_agendar_sesion y trg_validar_sesion_integridad rechacen:
      1. hora_fin <= hora_inicio
      2. empalme de horario contra una sesión programada activa del mismo terapeuta
      3. y permitan agendar, reprogramar y cancelar en horario libre (revertido con rollback).
    """
    with pg_conn.cursor() as cur:
        # 1. Horario inválido (fin antes que inicio)
        cur.execute(
            "CALL sp_agendar_sesion(%s, %s, %s, %s, %s, NULL, NULL)",
            (30, 1, "2027-07-01", "15:00", "14:00"),
        )
        id_inv, msg_inv = cur.fetchone()
        assert id_inv is None, f"Debió rechazar horario inválido, devolvió id={id_inv}"
        assert msg_inv

        # 2. Empalme exacto contra sesión #53 (asignación 30, 2026-10-18 14:23–15:23)
        cur.execute(
            "CALL sp_agendar_sesion(%s, %s, %s, %s, %s, NULL, NULL)",
            (30, 1, "2026-10-18", "14:30", "15:15"),
        )
        id_emp, msg_emp = cur.fetchone()
        assert id_emp is None, f"Debió rechazar empalme de horario, devolvió id={id_emp}"
        assert (
            "bloqueo" in msg_emp.lower()
            or "ya tiene una sesión" in msg_emp.lower()
            or "empalme" in msg_emp.lower()
        )

        # 3. Horario válido libre -> reprogramar -> cancelar
        cur.execute(
            "CALL sp_agendar_sesion(%s, %s, %s, %s, %s, NULL, NULL)",
            (30, 2, "2027-08-10", "10:00", "11:00"),
        )
        id_ok, msg_ok = cur.fetchone()
        assert id_ok is not None, f"Debió agendar en horario libre: {msg_ok}"

        cur.execute(
            "CALL sp_reprogramar_sesion(%s, %s, %s, %s, NULL)",
            (id_ok, "2027-08-11", "11:00", "12:00"),
        )
        (msg_rep,) = cur.fetchone()
        assert msg_rep

        cur.execute("CALL sp_cancelar_sesion(%s, NULL)", (id_ok,))
        (msg_can,) = cur.fetchone()
        assert msg_can


def test_ruta_agendar_sesion_rechaza_horario_invertido(admin_client):
    """POST /registra-sesion con hora_fin <= hora_inicio muestra pantalla controlada errorAgenda.html."""
    resp = admin_client.post(
        "/registra-sesion",
        data={
            "id_asignacion": "30",
            "id_modalidad": "1",
            "fecha": "2027-09-01",
            "hora_inicio": "16:00",
            "hora_fin": "15:00",
        },
        follow_redirects=False,
    )
    assert resp.status_code == 200
    assert "posterior" in resp.get_data(as_text=True).lower() or "horario" in resp.get_data(as_text=True).lower()


def test_generador_nota_soap_simulada():
    """El módulo clinica_soap extrae secciones S/O/A/P, resumen automático y palabras clave."""
    transcripcion = (
        "Terapeuta: ¿Cómo dormiste esta semana?\n"
        "Paciente: Tuve menos ansiedad laboral y dormí 7 horas aplicando respiración 4-7-8.\n"
        "Terapeuta: Excelente avance, continuaremos reforzando higiene del sueño."
    )
    resultado = clinica_soap.generar_nota_soap_simulada(
        transcripcion=transcripcion,
        nombre_paciente="Carlos Aguilar",
        fecha_sesion="2026-10-18",
        modalidad="Presencial",
    )
    assert set(resultado["nota_soap"].keys()) == {"subjetivo", "objetivo", "analisis", "plan"}
    assert all(resultado["nota_soap"][k].strip() for k in ("subjetivo", "objetivo", "analisis", "plan"))
    assert len(resultado["resumen_automatico"]) > 30
    assert isinstance(resultado["palabras_clave"], list) and len(resultado["palabras_clave"]) >= 1


def test_descargas_reportes_csv_excel_y_pdf(admin_client):
    """Los reportes descargables devuelven cabeceras HTTP y firmas binarias válidas (CSV, XLSX, PDF)."""
    r_csv = admin_client.get("/reportes/descargar/anonimizados/csv")
    assert r_csv.status_code == 200
    assert "text/csv" in r_csv.content_type
    contenido_csv = r_csv.data.decode("utf-8-sig")
    assert "Rango Etario" in contenido_csv
    assert "@" not in contenido_csv  # Sin correos / PII en reporte anonimizado

    r_xlsx = admin_client.get("/reportes/descargar/ranking/xlsx")
    assert r_xlsx.status_code == 200
    assert r_xlsx.data[:2] == b"PK"  # Firma ZIP válida de archivo .xlsx

    r_pdf = admin_client.get("/reportes/descargar/auditoria/pdf")
    assert r_pdf.status_code == 200
    assert r_pdf.data[:4] == b"%PDF"  # Firma válida de PDF


def test_vistas_highcharts_renderizan_por_jinja2_sin_ajax(admin_client, terapeuta_client, paciente_client):
    """Las vistas con Highcharts inyectan datos vía Jinja2 y no contienen fetch/AJAX."""
    for html in (
        admin_client.get("/tablero").get_data(as_text=True),
        terapeuta_client.get("/seguimiento/33").get_data(as_text=True),
        paciente_client.get("/bitacoras").get_data(as_text=True),
    ):
        assert "Highcharts.chart" in html
        assert "fetch(" not in html
        assert "XMLHttpRequest" not in html
