# Checklist del Documento Técnico, Guion de Video y Guía de Defensa Oral — Equipo 01

**Proyecto:** Plataforma web para seguimiento terapéutico y evaluación longitudinal de salud mental  
**Materia:** Bases de Datos Avanzadas — Entrega Final  
**Integrantes Oficiales del Equipo 01 (4 integrantes):**
1. **Rebeca Laredo González** — Matrícula `613587`
2. **Santiago Cano García** — Matrícula `624360`
3. **Juan Elizondo** — Matrícula `673425`
4. **Carlos Enrique Aguilar Sánchez** — Matrícula `685718`

---

## 1. Checklist del Documento Técnico (Formato APA + Rúbrica 55 pts)

Verifica antes de exportar a PDF que tu documento técnico incluya cada uno de estos puntos:

- [ ] **Portada APA oficial:** Nombre del proyecto, materia, docente, fecha y **los 4 integrantes oficiales** (Rebeca Laredo González `613587`, Santiago Cano García `624360`, Juan Elizondo `673425`, Carlos Enrique Aguilar Sánchez `685718`), sin contradicciones en tablas de roles o bitácoras.
- [ ] **Resumen y Planteamiento del Problema:** Necesidad de seguimiento terapéutico longitudinal, diferenciación clara de apoyo académico/terapéutico con **aviso clínico de no sustitución profesional ni emergencias**.
- [ ] **Arquitectura Híbrida (PG + MongoDB):** Insertar diagrama de [`docs/DIAGRAMAS_Y_ARQUITECTURA.md`](DIAGRAMAS_Y_ARQUITECTURA.md) explicando por qué los datos transaccionales/estructurados viven en **PostgreSQL 17 (3FN)** y los documentos variables (cuestionarios dinámicos, bitácoras, transcripciones/Nota SOAP e historial de versiones) en **MongoDB Atlas**.
- [ ] **Diseño Relacional y Normalización (0FN → 1FN → 2FN → 3FN):** Adjuntar [`docs/Normalizacion_3FN_y_Diccionario_Equipo01.xlsx`](Normalizacion_3FN_y_Diccionario_Equipo01.xlsx) e incluir en el documento los diagramas ER inicial y final (30 tablas) + justificación de baja lógica (R3).
- [ ] **Programación Avanzada en PostgreSQL:**
  - **78 Stored Procedures** (`sp_*`) con `EXCEPTION WHEN OTHERS` y acceso **100% exclusivo vía SP** desde Python (CERO SQL embebido — R1).
  - **5 SPs con Tablas Temporales (`CREATE TEMP TABLE ... ON COMMIT DROP`):** `sp_reporte_ranking_terapeutas`, `sp_reporte_evolucion_longitudinal`, `sp_reporte_avance_planes`, `sp_reporte_indicadores_anonimizados`, `sp_etl_extraer_pacientes_anonimizados`.
  - **8 Vistas (`vw_*`)** integradas al 100% desde Flask vía SP.
  - **9 Triggers (`trg_*`):** 6 de auditoría automática (`fn_auditoria_clinica`) + 3 reactivos/integridad (`trg_validar_sesion_integridad`, `trg_alerta_riesgo_instrumento` >= 15, `trg_progreso_reactivo_objetivo` 100%).
  - **Consultas Avanzadas:** Evidencia de [`sql/06_joins_y_consultas_avanzadas.sql`](../sql/06_joins_y_consultas_avanzadas.sql) (7 tipos de JOIN, agregaciones, 2 subconsultas, CTE, funciones de ventana y transacciones `SAVEPOINT`/`ROLLBACK`/`COMMIT`).
- [ ] **Base de Datos Documental (MongoDB Atlas):** Esquema de las **4 colecciones** (`cuestionarios_instrumentos`, `bitacoras_emocionales`, `resumenes_sesion_soap`, `historial_ediciones_clinicas`), índices y mecanismo de **compensación atómica PG ↔ MongoDB**.
- [ ] **Pipeline ETL de Preprocesamiento y Análisis ([`etl/pipeline_clinico.py`](../etl/pipeline_clinico.py)):**
  - Extracción híbrida (35 pacientes PG vía SP + 18 bitácoras + 16 respuestas en Atlas).
  - Transformación: pseudonimización **SHA-256 (`PAC-<hash>`)**, eliminación de PII, imputación de nulos, clasificación por cohorte y riesgo compuesto.
  - Hallazgos cuantitativos reales: **69.17%** adherencia promedio, **12.95** promedio en escalas, **6.61 h** sueño promedio, **correlación de Pearson sueño vs intensidad emocional = `-0.9289`** (a mayor descanso, menor intensidad emocional negativa).
  - Salidas: CSV, libro Excel de 5 hojas y JSON.
- [ ] **Aplicación Web SSR (Flask + Jinja2 + Highcharts):** Evidencia de las pantallas de los 3 roles, 0 endpoints SPA/AJAX (`| tojson`), reportes descargables en **CSV, Excel y PDF**, aviso clínico visible en toda la interfaz y hashes **Werkzeug `scrypt`** + RBAC.
- [ ] **Pruebas Automatizadas y Despliegue:** Captura de `python harness/verify_harness.py --strict` (0 errores, 0 advertencias), `python -m pytest -v` (38/38 PASS), enlace al repositorio GitHub, URL pública de GCP / `ubiquitous.udem.edu` y enlace al video de YouTube.
- [ ] **Referencias en formato APA 7ª edición** (documentación oficial de PostgreSQL 17, MongoDB, Flask, Jinja2, Werkzeug, Highcharts, Psycopg 3).

---

## 2. Guion de Video Demostrativo (YouTube — Duración máxima: 9 min 30 seg)

| Minuto | Sección | Qué mostrar en pantalla | Quién habla (sugerido) |
| :---: | :--- | :--- | :--- |
| **0:00 – 0:50** | Portada y Arquitectura Híbrida | Mostrar portada con los 3 integrantes, diagrama de arquitectura híbrida y el aviso clínico en `/login`. | Integrante 1 |
| **0:50 – 2:10** | Seguridad, Hashes y RBAC | Probar contraseña incorrecta (alerta flash) y cuenta inactiva (`paola.taha@gmail.com`). Entrar como Admin (`admin@clinica.com` / `12345`) y mostrar el Dashboard híbrido (PG + 4 colecciones MongoDB Atlas **Conectado**). | Integrante 1 |
| **2:10 – 3:40** | Admin: Catálogos, Reportes y Tablero Highcharts | Mostrar `/terapeutas` (especialidades), `/reportes` (SPs con tablas temporales + descarga en vivo de **Excel/PDF**), `/auditoria` (eventos creados por triggers) y `/tablero` (5 gráficas Highcharts anonimizadas + botón **Ejecutar Pipeline ETL**). | Integrante 2 |
| **3:40 – 5:45** | Terapeuta: Consulta SOAP, Planes y Seguimiento | Iniciar sesión como `paola.terapeuta@clinica.com` / `12345`. Abrir `/sesiones/53/consulta`, pulsar **Generar Borrador SOAP** desde transcripción y mostrar versiones en MongoDB. Mostrar `/planes/12` (objetivos + progreso), `/alertas` y `/seguimiento/33` (4 gráficas Highcharts con línea roja de umbral en `15`). | Integrante 2 |
| **5:45 – 7:15** | Paciente: Bitácora Emocional en Vivo y Cuestionario | Iniciar sesión como `carlos.paciente@clinica.com` / `12345`. Abrir `/bitacoras`, registrar una entrada emocional y mostrar cómo las 2 gráficas Highcharts se actualizan al instante. Abrir `/instrumentos/responder/17` (cuestionario **GAD-7** dinámico desde MongoDB Atlas) y demostrar bloqueo RBAC intentando entrar a `/auditoria` o `/pacientes`. | Integrante 3 |
| **7:15 – 8:40** | Base de Datos Avanzada, ETL y Pruebas | Mostrar en terminal: `python harness/verify_harness.py --strict` (0 errores, 0 advertencias), `python etl/pipeline_clinico.py` (correlación `-0.9289`) y `python -m pytest -v` (38/38 PASS). Mostrar brevemente `sql/06_joins_y_consultas_avanzadas.sql` y MongoDB Atlas. | Integrante 3 |
| **8:40 – 9:30** | Cierre y Conclusiones | Resumen de aprendizaje en bases de datos híbridas, seguridad clínica y URL desplegada en GCP / GitHub. | Todos |

---

## 3. Guía de Estudio para la Defensa Oral Individual (45 / 100 pts — 3 Preguntas por Integrante)

Cada integrante responderá **3 preguntas individuales** sobre cualquier parte del proyecto. Repasen estas 18 preguntas clave con respuestas directas y precisas:

### Bloque A — Diseño Relacional y PostgreSQL Avanzado
1. **¿Por qué tienen 30 tablas y cómo aseguraron la Tercera Forma Normal (3FN)?**  
   *Respuesta:* En 1FN eliminamos grupos repetitivos (especialidades, citas, objetivos, resultados) y llevamos documentos variables a MongoDB. En 2FN eliminamos dependencias parciales usando tablas puente (`rol_permiso`, `terapeuta_especialidad`) y PKs surrogadas por nivel jerárquico (`plan -> objetivo -> historial`). En 3FN eliminamos dependencias transitivas extrayendo 9 catálogos (`rol`, `estado_*`, `modalidad_sesion`, `especialidad`, `tipo_alerta`), evitando redundancia textual y anomalías de actualización.
2. **¿Cómo garantizan que NO exista SQL embebido en Python (Regla R1)?**  
   *Respuesta:* Toda operación sobre PostgreSQL en `app.py`, `mongo_db.py` y `etl/pipeline_clinico.py` usa únicamente `CALL sp_...(%s, ...)` y `FETCH ALL FROM <cursor>`. Además construimos un verificador AST (`harness/verify_harness.py`) que falla en modo `--strict` si detecta cualquier `SELECT/INSERT/UPDATE/DELETE`, f-string SQL o desajuste de aridad entre Python y los 78 SPs.
3. **¿Qué son y dónde usan las Tablas Temporales en los Stored Procedures?**  
   *Respuesta:* Usamos `CREATE TEMP TABLE ... ON COMMIT DROP` en **5 SPs analíticos**: `sp_reporte_ranking_terapeutas`, `sp_reporte_evolucion_longitudinal`, `sp_reporte_avance_planes`, `sp_reporte_indicadores_anonimizados` y `sp_etl_extraer_pacientes_anonimizados`. Permiten materializar agregaciones intermedias por transacción, aplicar funciones de ventana (`RANK() OVER`, `LAG()`, `AVG() OVER`) y limpiarse automáticamente al cerrar la transacción.
4. **¿Qué triggers implementaron y cómo funcionan los triggers reactivos?**  
   *Respuesta:* Tenemos **9 triggers**: **6 de auditoría** (`fn_auditoria_clinica` sobre `paciente`, `terapeuta`, `asignacion`, `sesion`, `plan_terapeutico`, `objetivo`) que leen usuario e IP configurados por transacción vía `sp_establecer_contexto_auditoria`; y **3 reactivos/integridad**: `trg_validar_sesion_integridad` (bloquea horarios invertidos o empalmes a nivel BD), `trg_alerta_riesgo_instrumento` (crea alerta automática en `alerta` cuando una puntuación es `>= 15.00`) y `trg_progreso_reactivo_objetivo` (al registrar `100%` en `historial_objetivo`, marca el objetivo como `Logrado` y cierra el plan si todos sus objetivos fueron logrados).
5. **¿Por qué utilizan baja lógica en vez de `DELETE`?**  
   *Respuesta:* En expedientes clínicos la trazabilidad longitudinal y auditoría son obligatorias; borrar físicamente rompería la historia clínica y la integridad referencial. Por eso `sp_dar_baja_paciente`, `sp_dar_baja_terapeuta` y `sp_cancelar_sesion` solo cambian `id_estado_*` usando catálogos normalizados.
6. **¿Qué diferencia hay entre `LEFT JOIN`, `RIGHT JOIN`, `FULL OUTER JOIN`, `SELF JOIN` y `CROSS JOIN` en su archivo `06_joins_y_consultas_avanzadas.sql`?**  
   *Respuesta:* `INNER` obtiene coincidencias exactas (sesiones con asignaciones activas); `LEFT` incluye todos los pacientes aunque no tengan sesiones/alertas; `RIGHT` conserva todas las especialidades aunque ningún terapeuta la tenga aún; `FULL OUTER` cruza pacientes con planes detectando huecos en ambos lados; `CROSS` genera la matriz teórica de modalidades × estados; y `SELF JOIN` compara sesiones del mismo terapeuta/paciente en fechas distintas para detectar patrones de seguimiento.
7. **¿Cómo usan `SAVEPOINT`, `ROLLBACK` y `COMMIT`?**  
   *Respuesta:* En transacciones multi-paso, `SAVEPOINT` permite revertir una operación fallida parcial (`ROLLBACK TO SAVEPOINT`) sin abortar toda la transacción; en `app.py` usamos `with conectar() as conexion:` con `commit()` explícito al éxito y `rollback()` en errores; y en `pytest` el fixture `pg_conn` revierte cada prueba con `rollback()` para mantener la BD intacta.

### Bloque B — Arquitectura Híbrida y MongoDB Atlas
8. **¿Por qué usan MongoDB además de PostgreSQL? ¿Por qué esas 4 colecciones?**  
   *Respuesta:* PostgreSQL sobresale en integridad referencial, transacciones ACID y reportes estructurados (3FN). MongoDB Atlas guarda 4 tipos de documentos clínicos de esquema flexible: `cuestionarios_instrumentos` (ítems/respuestas variables por escala), `bitacoras_emocionales` (arreglos dinámicos de detonantes/estrategias y notas libres), `resumenes_sesion_soap` (transcripciones extensas + subdocumento S/O/A/P) e `historial_ediciones_clinicas` (snapshots versionados).
9. **¿Cómo garantizan consistencia entre PostgreSQL y MongoDB si falla una de las dos bases?**  
   *Respuesta:* Mediante un patrón de **compensación** en `mongo_db.py`: primero insertamos el documento en MongoDB obteniendo su `ObjectId`, luego invocamos el SP en PostgreSQL (`sp_registrar_referencia_bitacora` / `sp_registrar_referencia_resumen`). Si PostgreSQL rechaza la operación (por ejemplo FK inválida), hacemos `conn_pg.rollback()` y eliminamos inmediatamente el documento recién insertado en MongoDB (`delete_one`), garantizando cero documentos huérfanos (verificado en `test_mongodb_atlas_cuatro_colecciones_y_compensacion_pg`).
10. **¿Qué índices crearon en MongoDB y por qué?**  
    *Respuesta:* Índices compuestos por `(id_paciente_pg, fecha_registro DESC)` en bitácoras y cuestionarios para consultas longitudinales cronológicas, índice único `(id_sesion_pg)` en `resumenes_sesion_soap` para evitar notas SOAP duplicadas por sesión, e índice `(id_documento_origen, version DESC)` en `historial_ediciones_clinicas` para recuperar la versión más reciente rápidamente.

### Bloque C — Backend Flask, Jinja2, Seguridad y Highcharts
11. **¿Por qué no usan `jsonify`, `fetch()` ni frameworks SPA como React?**  
    *Respuesta:* Por requisito arquitectónico (R2): toda la comunicación Backend ↔ Frontend es **100% SSR con Jinja2** (`render_template`, `redirect(url_for(...))` bajo patrón Post/Redirect/Get y `flash()`). Incluso las gráficas de **Highcharts** reciben los datos calculados en el servidor e inyectados directamente con el filtro `{{ datos | tojson }}`, sin llamadas AJAX.
12. **¿Cómo protegen las contraseñas y sesiones de usuario?**  
    *Respuesta:* Todas las contraseñas se almacenan con hashes `scrypt` generados por `werkzeug.security.generate_password_hash` y verificados con `check_password_hash` (comprobado sobre el 100% de los usuarios en `test_todos_los_usuarios_tienen_hash_werkzeug_seguro`). Las cookies usan `HttpOnly=True`, `SameSite='Lax'`, `session.clear()` en login contra *session fixation* y todas las credenciales viven en `.env` (excluido de Git).
13. **¿Cómo aplican RBAC y confidencialidad clínica?**  
    *Respuesta:* Tres capas: (1) guardia global `@app.before_request` (`proteger_rutas`) que bloquea cualquier ruta sin sesión; (2) decorador `@rol_requerido(...)` que restringe cada ruta por rol (`1=Admin`, `2=Terapeuta`, `3=Paciente`) — bloqueando explícitamente al **Administrador** de acceder a bitácoras emocionales, notas SOAP y seguimiento clínico privado; y (3) validación de **propiedad del dato** vía SPs (`sp_validar_propiedad_paciente`, `sp_validar_propiedad_sesion`, `sp_obtener_plan_detalle`) para que un terapeuta o paciente nunca vea información de otro.
14. **¿Qué hace el generador automático simulado de Nota SOAP (`clinica_soap.py`)?**  
    *Respuesta:* Analiza la transcripción capturada durante la consulta, separa intervenciones del paciente, detecta palabras clave de riesgo y progreso, y construye un borrador estructurado **S (Subjetivo), O (Objetivo), A (Análisis), P (Plan)** + resumen automático sujeto a validación del terapeuta, guardando cada edición como nueva versión en `historial_ediciones_clinicas`.

### Bloque D — ETL, Analítica, Pruebas y Despliegue
15. **¿Qué hace exactamente cada fase (E-T-L) de su Pipeline `etl/pipeline_clinico.py`?**  
    *Respuesta:* **Extract:** invoca SPs de PostgreSQL (`sp_etl_extraer_pacientes_anonimizados`, ranking, indicadores) y consulta `bitacoras_emocionales` y `cuestionarios_instrumentos` en MongoDB Atlas. **Transform:** elimina toda PII, pseudonimiza IDs con **SHA-256** (`PAC-<hash>`), imputa nulos, clasifica cohortes etarias y riesgo compuesto, calcula adherencia, deltas emocionales y la **correlación de Pearson entre horas de sueño e intensidad emocional (`-0.9289`)**. **Load:** exporta CSV, libro Excel de 5 hojas y resumen JSON en `etl/output/`, visible y descargable desde `/tablero`.
16. **¿Qué significa la correlación `-0.9289` que encontró el ETL?**  
    *Respuesta:* Es una correlación lineal negativa fuerte entre horas de sueño y nivel de intensidad emocional negativa reportada en las bitácoras de MongoDB Atlas: en el conjunto de datos clínicos simulados, los días con menos horas de sueño se asocian consistentemente con mayor intensidad emocional (ansiedad/estrés), lo cual ilustra cómo combinar fuentes híbridas genera evidencia accionable sin exponer identidad del paciente.
17. **¿Cómo verifican automáticamente la calidad antes de entregar o desplegar?**  
    *Respuesta:* Ejecutamos dos comandos reproducibles: `python harness/verify_harness.py --strict` (valida R1, R2, aridad de los 78 SPs, 46 rutas, plantillas Jinja2 y métricas de rúbrica con 0 errores y 0 advertencias) y `python -m pytest -v` (38 pruebas automatizadas que validan auth, hashes, RBAC, CRUD con rollback, triggers, 5 SPs temporales, 8 vistas, 7 JOINs, MongoDB Atlas con compensación, descargas CSV/Excel/PDF y ETL).
18. **¿Cómo funciona la conexión a Google Cloud SQL desde `app.py` y el despliegue con Gunicorn?**  
    *Respuesta:* `wsgi.py` expone `application` para `gunicorn` detrás de `nginx` en Google Compute Engine. En `app.py`, `conectar()` lee las variables de entorno `.env` y detecta automáticamente si `DB_HOST` es un Unix socket de Cloud SQL Auth Proxy (`/cloudsql/...`) o un host TCP con `sslmode=require`, evitando cambiar código entre desarrollo local y producción.
