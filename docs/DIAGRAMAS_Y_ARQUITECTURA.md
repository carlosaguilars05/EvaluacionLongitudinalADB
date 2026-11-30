# Diagramas Entidad-Relación y Arquitectura Híbrida — Equipo 01

**Proyecto:** Plataforma web para seguimiento terapéutico y evaluación longitudinal de salud mental  
**Integrantes Oficiales (Equipo 01):**
- Rebeca Laredo González (`613587`)
- Santiago Cano García (`624360`)
- Juan Elizondo (`673425`)
- Carlos Enrique Aguilar Sánchez (`685718`)

---

## 1. Diagrama ER Inicial (Modelo Base — 1ra / 2da Entrega)

Representa el núcleo inicial antes de expandir la normalización completa a 30 tablas, triggers, evaluación psicométrica longitudinal y puente documental con MongoDB Atlas:

```mermaid
erDiagram
    USUARIO ||--o| PACIENTE : "perfil_paciente"
    USUARIO ||--o| TERAPEUTA : "perfil_terapeuta"
    ROL ||--o{ USUARIO : "asigna_rol"
    TERAPEUTA ||--o{ ASIGNACION_TERAPEUTA_PACIENTE : "atiende"
    PACIENTE ||--o{ ASIGNACION_TERAPEUTA_PACIENTE : "es_asignado"
    ASIGNACION_TERAPEUTA_PACIENTE ||--o{ SESION : "programa"
    MODALIDAD_SESION ||--o{ SESION : "define_modalidad"
    ESTADO_SESION ||--o{ SESION : "estado"
```

---

## 2. Diagrama ER Final Normalizado en 3FN (PostgreSQL 17 — 30 Tablas)

### 2.1 Dominio de Seguridad, RBAC, Auditoría y Directorio Clínico

```mermaid
erDiagram
    ROL ||--o{ USUARIO : "tiene"
    ESTADO_USUARIO ||--o{ USUARIO : "estatus"
    ROL ||--o{ ROL_PERMISO : "posee"
    PERMISO ||--o{ ROL_PERMISO : "otorga"
    USUARIO ||--o{ AUDITORIA : "registra_evento"

    USUARIO ||--o| PACIENTE : "identidad"
    ESTADO_PACIENTE ||--o{ PACIENTE : "estatus_logico"
    USUARIO ||--o| TERAPEUTA : "identidad"
    ESTADO_TERAPEUTA ||--o{ TERAPEUTA : "estatus_logico"
    TERAPEUTA ||--o{ TERAPEUTA_ESPECIALIDAD : "certifica"
    ESPECIALIDAD ||--o{ TERAPEUTA_ESPECIALIDAD : "catalogo"

    TERAPEUTA ||--o{ ASIGNACION_TERAPEUTA_PACIENTE : "atiende"
    PACIENTE ||--o{ ASIGNACION_TERAPEUTA_PACIENTE : "asignado_a"
    ESTADO_ASIGNACION ||--o{ ASIGNACION_TERAPEUTA_PACIENTE : "vigencia"
```

### 2.2 Dominio Clínico Longitudinal, Evaluación Psicométrica, Alertas y Puentes MongoDB

```mermaid
erDiagram
    ASIGNACION_TERAPEUTA_PACIENTE ||--o{ SESION : "agenda"
    MODALIDAD_SESION ||--o{ SESION : "modalidad"
    ESTADO_SESION ||--o{ SESION : "estado"
    SESION ||--o{ REFERENCIA_RESUMEN : "enlaza_soap_mongo"

    ASIGNACION_TERAPEUTA_PACIENTE ||--o{ PLAN_TERAPEUTICO : "define"
    ESTADO_PLAN ||--o{ PLAN_TERAPEUTICO : "estado"
    PLAN_TERAPEUTICO ||--o{ OBJETIVO : "contiene"
    ESTADO_OBJETIVO ||--o{ OBJETIVO : "estado"
    OBJETIVO ||--o{ HISTORIAL_OBJETIVO : "registra_avance"

    INSTRUMENTO ||--o{ DIMENSION_INSTRUMENTO : "subescalas"
    INSTRUMENTO ||--o{ APLICACION_INSTRUMENTO : "instancia"
    PACIENTE ||--o{ APLICACION_INSTRUMENTO : "responde"
    TERAPEUTA ||--o{ APLICACION_INSTRUMENTO : "asigna"
    APLICACION_INSTRUMENTO ||--o{ RESULTADO_INSTRUMENTO : "puntuaciones"
    DIMENSION_INSTRUMENTO ||--o{ RESULTADO_INSTRUMENTO : "mide"

    PACIENTE ||--o{ ALERTA : "genera_alerta"
    TIPO_ALERTA ||--o{ ALERTA : "severidad"
    PACIENTE ||--o{ REFERENCIA_BITACORA : "enlaza_bitacora_mongo"
```

---

## 3. Diagrama de Arquitectura Híbrida (GCP + MongoDB Atlas + SSR Jinja2 + ETL)

```mermaid
flowchart LR
    U["Navegador Web (Admin / Terapeuta / Paciente)<br/>HTML5 + CSS + Highcharts SVG (SSR | tojson)"]
    NGX["Nginx Reverse Proxy<br/>(Google Compute Engine — Puerto 80/443)"]
    GUNI["Gunicorn WSGI (wsgi.py)<br/>Flask + Jinja2 (46 rutas, 0 AJAX/SPA)"]
    MOD["Módulos Python<br/>mongo_db.py · clinica_soap.py · reportes_export.py"]
    ETL["Pipeline ETL Híbrido<br/>etl/pipeline_clinico.py (SHA-256 + Pearson)"]
    PG[("Google Cloud SQL — PostgreSQL 17 (BD)<br/>30 Tablas 3FN · 8 Vistas · 78 SPs (5 Temp) · 9 Triggers<br/>Acceso 100% vía CALL sp_*")]
    MONGO[("MongoDB Atlas (GCP Cluster0)<br/>clinica_salud_mental (4 Colecciones)<br/>cuestionarios · bitacoras · soap · historial")]
    OUT["Salidas Analíticas y Reportes<br/>CSV · Excel (.xlsx) · PDF · JSON"]

    U <-->|"HTTP POST/GET (PRG + Cookies HttpOnly)"| NGX
    NGX <--> GUNI
    GUNI --> MOD
    GUNI -->|"Solo CALL sp_* / FETCH ALL"| PG
    MOD -->|"PyMongo TLS (certifi) + Compensación"| MONGO
    MOD -->|"Solo CALL sp_*"| PG
    ETL -->|"Solo CALL sp_*"| PG
    ETL -->|"Lectura analítica"| MONGO
    ETL --> OUT
    MOD --> OUT
```

---

## 4. Control de Acceso (RBAC) y Confidencialidad Clínica (Regla R4)

```mermaid
flowchart TD
    REQ["Petición HTTP"] --> GUARD{"@app.before_request<br/>¿Sesión activa?"}
    GUARD -- No --> LOGIN["Redirect /login"]
    GUARD -- Sí --> RBAC{"@rol_requerido(...)"}
    RBAC -- "Rol 1 (Admin)" --> ADM["Dashboard PG+Mongo · Tablero Anonimizado · CRUD Catálogos<br/>Agenda Global · Reportes CSV/XLSX/PDF · Auditoría<br/>BLOQUEADO en Bitácoras, SOAP y Seguimiento Privado"]
    RBAC -- "Rol 2 (Terapeuta)" --> TER["Mis Pacientes · Agenda Propia · Consulta/Nota SOAP<br/>Planes/Objetivos · Cuestionarios · Seguimiento Highcharts<br/>Validación estricta de propiedad por SP"]
    RBAC -- "Rol 3 (Paciente)" --> PAC["Mi Agenda (solo lectura) · Mi Bitácora Emocional + Gráficas<br/>Responder Cuestionarios · Mis Planes (solo lectura)<br/>BLOQUEADO en rutas Admin/Terapeuta y datos ajenos"]
```
