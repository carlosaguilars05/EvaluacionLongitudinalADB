"""
Pruebas de Autenticación, Hashes Werkzeug, RBAC, Propiedad del Dato y Confidencialidad Clínica (R4).
"""

from __future__ import annotations

import pytest

from tests.conftest import iniciar_sesion


@pytest.mark.parametrize(
    "ruta",
    [
        "/",
        "/tablero",
        "/pacientes",
        "/terapeutas",
        "/asignaciones",
        "/sesiones",
        "/mis_pacientes",
        "/planes",
        "/instrumentos",
        "/bitacoras",
        "/alertas",
        "/reportes",
        "/auditoria",
        "/seguimiento/33",
    ],
)
def test_rutas_protegidas_redirigen_a_login_sin_sesion(client, ruta):
    """El guardia global @app.before_request bloquea cualquier ruta sin sesión."""
    resp = client.get(ruta, follow_redirects=False)
    assert resp.status_code == 302
    assert "/login" in resp.headers.get("Location", "")


def test_login_correo_inexistente_muestra_error(client):
    resp = client.post(
        "/login",
        data={"correo": "noexiste@clinica.com", "password": "12345"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    texto = resp.get_data(as_text=True)
    assert "no existe" in texto.lower() or "correo" in texto.lower()
    with client.session_transaction() as sess:
        assert "usuario_id" not in sess


def test_login_password_incorrecta_rechazada_con_hash(client):
    resp = client.post(
        "/login",
        data={"correo": "admin@clinica.com", "password": "password_erronea"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    texto = resp.get_data(as_text=True)
    assert "incorrecta" in texto.lower()
    with client.session_transaction() as sess:
        assert "usuario_id" not in sess


def test_login_cuenta_inactiva_bloqueada(client):
    resp = client.post(
        "/login",
        data={"correo": "paola.taha@gmail.com", "password": "ZeusFernando"},
        follow_redirects=True,
    )
    assert resp.status_code == 200
    texto = resp.get_data(as_text=True)
    assert "inactiva" in texto.lower()
    with client.session_transaction() as sess:
        assert "usuario_id" not in sess


def test_todos_los_usuarios_tienen_hash_werkzeug_seguro(pg_conn):
    """Ningún usuario en PostgreSQL debe almacenar contraseñas en texto plano ni $dummy$."""
    with pg_conn.cursor() as cur:
        cur.execute("CALL sp_listar_usuarios_para_migracion('cur_test_hashes', NULL)")
        cur.execute("FETCH ALL FROM cur_test_hashes")
        usuarios = cur.fetchall()

    assert len(usuarios) >= 10
    for id_usuario, correo, pw_hash in usuarios:
        assert pw_hash is not None, f"Usuario {correo} ({id_usuario}) tiene hash NULL"
        assert "$dummy$" not in pw_hash, f"Usuario {correo} conserva placeholder $dummy$"
        assert pw_hash.startswith(("scrypt:", "pbkdf2:")), (
            f"Usuario {correo} no usa hash Werkzeug seguro: {pw_hash[:20]}"
        )


def test_login_y_logout_establecen_y_limpian_sesion(client):
    resp = iniciar_sesion(client, "terapeuta_invalido@x.com", "123")
    assert resp.status_code == 200

    resp_ok = iniciar_sesion(client, "paola.terapeuta@clinica.com", "12345")
    assert resp_ok.status_code == 302
    with client.session_transaction() as sess:
        assert sess.get("usuario_rol") == 2
        assert sess.get("terapeuta_id") == 11
        assert sess.get("usuario_correo") == "paola.terapeuta@clinica.com"

    resp_out = client.get("/logout", follow_redirects=False)
    assert resp_out.status_code == 302
    with client.session_transaction() as sess:
        assert "usuario_id" not in sess
        assert "terapeuta_id" not in sess


def test_rbac_admin_permitido_y_bloqueado_en_contenido_clinico_privado(admin_client):
    """Admin (rol 1) opera administración global pero está bloqueado en alertas y datos clínicos privados (R4)."""
    for ruta_ok in ("/", "/tablero", "/pacientes", "/terapeutas", "/asignaciones", "/sesiones", "/reportes", "/auditoria"):
        resp = admin_client.get(ruta_ok, follow_redirects=False)
        assert resp.status_code == 200, f"Admin debería tener 200 en {ruta_ok}, recibió {resp.status_code}"

    for ruta_privada in (
        "/alertas",
        "/mis_pacientes",
        "/bitacoras",
        "/bitacoras/paciente/33",
        "/planes",
        "/planes/12",
        "/instrumentos",
        "/sesiones/53/consulta",
        "/seguimiento/33",
    ):
        resp = admin_client.get(ruta_privada, follow_redirects=False)
        assert resp.status_code == 302, (
            f"Admin debe estar bloqueado (302) en contenido privado {ruta_privada}, recibió {resp.status_code}"
        )


def test_rbac_admin_bloqueado_en_alertas_y_reportes_clinicos_nominales(admin_client):
    """Admin (rol 1) no puede consultar ni descargar reportes clínicos nominales ni atender alertas."""
    for ruta_clinica in (
        "/reportes?vista=progreso",
        "/reportes?vista=instrumentos",
        "/reportes?vista=planes",
        "/reportes?vista=evolucion",
        "/reportes/descargar/progreso/pdf",
        "/reportes/descargar/instrumentos/xlsx",
        "/reportes/descargar/planes/csv",
    ):
        resp = admin_client.get(ruta_clinica, follow_redirects=False)
        assert resp.status_code == 302, f"Admin debe recibir 302 en reporte clínico {ruta_clinica}"

    resp_post = admin_client.post("/alertas/atender/1", follow_redirects=False)
    assert resp_post.status_code == 302, "Admin no debe poder cerrar alertas clínicas."


def test_csrf_protege_formularios_post_cuando_esta_activo(client):
    """Con CSRF habilitado, POST sin token válido devuelve 400 y con token de plantilla procede."""
    import re
    import app as clinica_app

    prev = clinica_app.app.config.get("CSRF_ENABLED")
    clinica_app.app.config["CSRF_ENABLED"] = True
    try:
        # 1. POST sin token CSRF -> bloqueado con 400
        resp_sin = client.post(
            "/login",
            data={"correo": "admin@clinica.com", "password": "12345"},
            follow_redirects=False,
        )
        assert resp_sin.status_code == 400

        # 2. Extraer token CSRF real del HTML de /login -> permitido (302)
        html_login = client.get("/login").get_data(as_text=True)
        match = re.search(r'name="csrf_token"\s+value="([0-9a-f]+)"', html_login)
        assert match is not None, "Falta campo oculto csrf_token en login.html"

        resp_con = client.post(
            "/login",
            data={"correo": "admin@clinica.com", "password": "12345", "csrf_token": match.group(1)},
            follow_redirects=False,
        )
        assert resp_con.status_code == 302
    finally:
        if prev is None:
            clinica_app.app.config.pop("CSRF_ENABLED", None)
        else:
            clinica_app.app.config["CSRF_ENABLED"] = prev


def test_rbac_terapeuta_propiedad_y_aislamiento(terapeuta_client):
    """Terapeuta 11 accede a sus pacientes/sesiones/planes y es bloqueado en rutas Admin y pacientes ajenos."""
    for ruta_propia in (
        "/mis_pacientes",
        "/sesiones",
        "/planes",
        "/planes/12",
        "/instrumentos",
        "/alertas",
        "/reportes",
        "/bitacoras/paciente/33",
        "/sesiones/53/consulta",
        "/seguimiento/33",
    ):
        resp = terapeuta_client.get(ruta_propia, follow_redirects=False)
        assert resp.status_code == 200, f"Terapeuta 11 debería tener 200 en {ruta_propia}, recibió {resp.status_code}"

    # Bloqueado en rutas exclusivas de Admin o de Paciente
    for ruta_bloqueada in ("/pacientes", "/terapeutas", "/asignaciones", "/auditoria", "/tablero", "/bitacoras"):
        resp = terapeuta_client.get(ruta_bloqueada, follow_redirects=False)
        assert resp.status_code == 302, f"Terapeuta debe recibir 302 en {ruta_bloqueada}"

    # Bloqueado por propiedad en pacientes/sesiones de otro terapeuta (paciente 1, sesión 1)
    for ruta_ajena in ("/seguimiento/1", "/bitacoras/paciente/1", "/sesiones/1/consulta"):
        resp = terapeuta_client.get(ruta_ajena, follow_redirects=False)
        assert resp.status_code == 302, f"Terapeuta 11 no debe acceder a recurso ajeno {ruta_ajena}"

    resp_cancel_ajena = terapeuta_client.post("/cancelar-sesion/1", follow_redirects=False)
    assert resp_cancel_ajena.status_code == 302


def test_terapeuta_filtra_planes_y_cuestionarios_por_paciente(terapeuta_client):
    """Desde Mis Pacientes, ?id_paciente filtra /planes e /instrumentos y bloquea pacientes ajenos."""
    r_planes = terapeuta_client.get("/planes?id_paciente=33", follow_redirects=False)
    assert r_planes.status_code == 200
    html_p = r_planes.get_data(as_text=True)
    assert "Carlos" in html_p
    assert "Ver todos mis pacientes" in html_p
    assert "#11" not in html_p  # Plan #11 pertenece a paciente 29, no a 33

    r_inst = terapeuta_client.get("/instrumentos?id_paciente=33", follow_redirects=False)
    assert r_inst.status_code == 200
    html_i = r_inst.get_data(as_text=True)
    assert "Carlos" in html_i
    assert "Ver todos mis pacientes" in html_i
    tbody_i = html_i.split("<tbody>", 1)[1]
    assert "Alma Solis" not in tbody_i
    assert "#13" not in tbody_i and "#14" not in tbody_i

    # Paciente ajeno (id_paciente=1) debe ser rechazado (302)
    assert terapeuta_client.get("/planes?id_paciente=1", follow_redirects=False).status_code == 302
    assert terapeuta_client.get("/instrumentos?id_paciente=1", follow_redirects=False).status_code == 302


def test_rbac_paciente_solo_sus_datos(paciente_client):
    """Paciente 33 accede a sus vistas y es bloqueado en rutas de Admin/Terapeuta o ajenas."""
    for ruta_propia in ("/sesiones", "/planes", "/planes/12", "/instrumentos", "/bitacoras", "/instrumentos/responder/17"):
        resp = paciente_client.get(ruta_propia, follow_redirects=False)
        assert resp.status_code == 200, f"Paciente 33 debería tener 200 en {ruta_propia}, recibió {resp.status_code}"

    for ruta_bloqueada in (
        "/pacientes",
        "/terapeutas",
        "/asignaciones",
        "/nuevaSesion",
        "/alertas",
        "/reportes",
        "/auditoria",
        "/tablero",
        "/mis_pacientes",
        "/seguimiento/33",
        "/sesiones/53/consulta",
        "/bitacoras/paciente/29",
    ):
        resp = paciente_client.get(ruta_bloqueada, follow_redirects=False)
        assert resp.status_code == 302, f"Paciente debe recibir 302 en {ruta_bloqueada}"


def test_aviso_clinico_obligatorio_visible_en_login_y_vistas(client, admin_client, paciente_client):
    """El aviso clínico/emergencias (R4) debe renderizarse en login y en las vistas autenticadas."""
    for html in (
        client.get("/login").get_data(as_text=True),
        admin_client.get("/").get_data(as_text=True),
        paciente_client.get("/bitacoras").get_data(as_text=True),
    ):
        texto = html.lower()
        assert "no sustituye" in texto
        assert "emergencias" in texto
