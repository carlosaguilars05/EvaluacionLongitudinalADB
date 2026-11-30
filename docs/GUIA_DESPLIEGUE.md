# Guía de Despliegue en Producción — Sistema de Gestión Clínica (Equipo 01)

**Proyecto:** Plataforma web para seguimiento terapéutico y evaluación longitudinal de salud mental  
**Materia:** Bases de Datos Avanzadas — **Equipo 01**  
**Integrantes:** Rebeca Laredo González (`613587`), Santiago Cano García (`624360`), Juan Elizondo (`673425`), Carlos Enrique Aguilar Sánchez (`685718`)  
**Repositorio:** `https://github.com/carlosaguilars05/EvaluacionLongitudinalADB`  
**Aplicación Pública (GCP):** `http://136.114.198.50/login`  
**Video Demostrativo (YouTube):** `https://www.youtube.com/watch?v=PFP2jx-b_50`

---

## Arquitectura de Despliegue Objetivo

1. **Google Cloud SQL for PostgreSQL (PG 17):** Base relacional `"BD"` en 3FN (30 tablas, 8 vistas `vw_*`, 78 Stored Procedures `sp_*`, 11 triggers `trg_*`).
2. **MongoDB Atlas (Cluster0 en región GCP):** Base documental `clinica_salud_mental` con las 4 colecciones clínicas flexibles (`cuestionarios_instrumentos`, `bitacoras_emocionales`, `resumenes_sesion_soap`, `historial_ediciones_clinicas`).
3. **Google Compute Engine (VM Ubuntu 24.04 LTS):** Aplicación Flask + Jinja2 ejecutada con `gunicorn` (`wsgi:application`, envuelta con `ProxyFix` de Werkzeug) bajo `systemd`, detrás de `nginx` como *reverse proxy* en el puerto HTTP `80` (y HTTPS opcional con Certbot).
4. **Publicación Académica (`ubiquitous.udem.edu`):** Despliegue espejo o portal con enlaces oficiales al repositorio y servidor público.

> **Seguridad obligatoria (R4):** Ningún secreto (`.env`, contraseñas de BD, `MONGO_URI` ni `FLASK_SECRET_KEY`) debe subirse a Git. Todas las variables se configuran exclusivamente en el servidor destino.

---

## Paso 1 — Google Cloud SQL for PostgreSQL

### 1.1 Crear instancia y base de datos
Desde Google Cloud Console o con `gcloud CLI`:

```bash
# 1. Definir variables del proyecto GCP
export PROJECT_ID="tu-proyecto-gcp"
export REGION="us-central1"
export INSTANCE_NAME="clinica-pg-eq01"

gcloud config set project "$PROJECT_ID"

# 2. Crear instancia PostgreSQL 17
gcloud sql instances create "$INSTANCE_NAME" \
  --database-version=POSTGRES_17 \
  --tier=db-f1-micro \
  --region="$REGION" \
  --storage-type=SSD \
  --storage-size=10GB

# 3. Crear usuario de aplicación "usuario" (usa una contraseña fuerte)
gcloud sql users create usuario \
  --instance="$INSTANCE_NAME" \
  --password="CAMBIA_ESTA_CONTRASENA_FUERTE"

# 4. Crear base de datos con el nombre exacto "BD"
gcloud sql databases create BD --instance="$INSTANCE_NAME"
```

### 1.2 Importar `backup_BD.sql` en Cloud SQL
Opción recomendada vía **Cloud SQL Auth Proxy** (o desde la VM de Compute Engine):

```bash
# En la VM de Compute Engine, instalar Cloud SQL Auth Proxy:
curl -o cloud-sql-proxy https://storage.googleapis.com/cloud-sql-connectors/cloud-sql-proxy/v2.14.1/cloud-sql-proxy.linux.amd64
chmod +x cloud-sql-proxy
sudo mv cloud-sql-proxy /usr/local/bin/

# Obtener CONNECTION_NAME (formato: proyecto:region:clinica-pg-eq01)
gcloud sql instances describe "$INSTANCE_NAME" --format="value(connectionName)"

# Iniciar proxy en socket Unix (/cloudsql) o localhost:5432
sudo mkdir -p /cloudsql && sudo chown $USER:$USER /cloudsql
cloud-sql-proxy --unix-socket /cloudsql "$CONNECTION_NAME" &

# Importar el respaldo portable oficial (sin OWNER rígido ni \restrict; compatible con psql 15/16/17)
PGPASSWORD="CAMBIA_ESTA_CONTRASENA_FUERTE" psql \
  -h /cloudsql/"$CONNECTION_NAME" \
  -U usuario \
  -d BD \
  -v ON_ERROR_STOP=1 \
  -f backup_BD.sql
```

> **Compatibilidad nativa en `app.py`:** Cuando `DB_HOST` inicia con `/` (por ejemplo `/cloudsql/proyecto:us-central1:clinica-pg-eq01`), `conectar()` en `app.py` omite automáticamente `port` y `sslmode` y conecta directo por Unix socket de Cloud SQL. Si conectas por IP pública/privada, mantén `DB_SSLMODE=require`.

---

## Paso 2 — MongoDB Atlas (Red Autorizada para GCP)

El clúster de MongoDB Atlas (`clinica_salud_mental`) ya está creado y poblado con las 4 colecciones de la Fase 4. Para permitir acceso desde la VM de Google Compute Engine:

1. Obtén la IP externa estática de tu VM de Compute Engine (`gcloud compute instances list`).
2. Entra a **MongoDB Atlas → Security → Network Access → + ADD IP ADDRESS**.
3. Agrega la IP externa de tu VM (con comentario `GCP Compute Engine Equipo 01`).
4. Usa el mismo `MONGO_URI` (`mongodb+srv://...`) y `MONGO_DB_NAME=clinica_salud_mental` en el archivo `.env` del servidor.
5. Verifica que las colecciones y enlaces existan (si usas una instancia fresca de PG, ejecuta `python scripts/seed_mongo.py` — es 100% idempotente).

---

## Paso 3 — Google Compute Engine (VM Ubuntu + Gunicorn + Nginx)

### 3.1 Crear la VM y habilitar tráfico HTTP/HTTPS

```bash
gcloud compute instances create clinica-web-eq01 \
  --zone=us-central1-a \
  --machine-type=e2-small \
  --image-family=ubuntu-2404-lts-amd64 \
  --image-project=ubuntu-os-cloud \
  --tags=http-server,https-server \
  --scopes=https://www.googleapis.com/auth/sqlservice.admin

# Asegurar reglas de firewall para puertos 80 y 443
gcloud compute firewall-rules create allow-http-clinica \
  --allow=tcp:80 --target-tags=http-server || true
```

### 3.2 Instalar dependencias del sistema y clonar el repositorio

Conéctate por SSH (`gcloud compute ssh clinica-web-eq01 --zone=us-central1-a`):

```bash
sudo apt update && sudo apt upgrade -y
sudo apt install -y python3 python3-venv python3-pip git nginx postgresql-client

sudo mkdir -p /var/www/clinica
sudo chown -R $USER:$USER /var/www/clinica
cd /var/www/clinica

git clone https://github.com/carlosaguilars05/EvaluacionLongitudinalADB.git .

python3 -m venv .venv
source .venv/bin/activate
pip install --upgrade pip
pip install -r requirements.txt
```

### 3.3 Configurar `.env` de producción

Copia la plantilla y edita las credenciales reales (nunca commitees este archivo):

```bash
cp .env.example .env
chmod 600 .env
nano .env
```

Ejemplo de `.env` en producción:

```env
FLASK_SECRET_KEY=<genera con: python3 -c "import secrets; print(secrets.token_hex(32))">
ETL_ANON_SALT=<genera con: python3 -c "import secrets; print(secrets.token_hex(16))">
FLASK_DEBUG=false
FLASK_HOST=127.0.0.1
FLASK_PORT=8000
FLASK_COOKIE_SECURE=false   # Cambia a "true" cuando actives HTTPS con Certbot

# PostgreSQL en Cloud SQL (Unix socket vía Cloud SQL Auth Proxy)
DB_HOST=/cloudsql/tu-proyecto-gcp:us-central1:clinica-pg-eq01
DB_PORT=5432
DB_NAME=BD
DB_USER=usuario
DB_PASSWORD=<tu-password-cloud-sql>
DB_SSLMODE=require

# MongoDB Atlas (GCP)
MONGO_URI=mongodb+srv://<usuario>:<password>@cluster0.yf8v5zo.mongodb.net/
MONGO_DB_NAME=clinica_salud_mental
```

### 3.4 Verificar conexión, ETL y suite de pruebas en el servidor

```bash
source .venv/bin/activate
python harness/verify_harness.py --strict
python etl/pipeline_clinico.py
python -m pytest -v
```

### 3.5 Servicio `systemd` para Cloud SQL Proxy y Gunicorn

**1. Servicio del proxy (`sudo nano /etc/systemd/system/cloud-sql-proxy.service`):**

```ini
[Unit]
Description=Google Cloud SQL Auth Proxy (Equipo 01)
After=network.target

[Service]
Type=simple
User=www-data
ExecStartPre=/bin/mkdir -p /cloudsql
ExecStart=/usr/local/bin/cloud-sql-proxy --unix-socket /cloudsql tu-proyecto-gcp:us-central1:clinica-pg-eq01
Restart=always

[Install]
WantedBy=multi-user.target
```

**2. Servicio Gunicorn (`sudo nano /etc/systemd/system/clinica-flask.service`):**

```ini
[Unit]
Description=Gunicorn — Sistema de Gestión Clínica (Equipo 01)
After=network.target cloud-sql-proxy.service

[Service]
User=www-data
Group=www-data
WorkingDirectory=/var/www/clinica
EnvironmentFile=/var/www/clinica/.env
ExecStart=/var/www/clinica/.venv/bin/gunicorn --workers 3 --bind 127.0.0.1:8000 --timeout 120 wsgi:application
Restart=always

[Install]
WantedBy=multi-user.target
```

Habilitar permisos y servicios:

```bash
sudo chown -R www-data:www-data /var/www/clinica
sudo systemctl daemon-reload
sudo systemctl enable --now cloud-sql-proxy.service clinica-flask.service
sudo systemctl status clinica-flask.service --no-pager
```

### 3.6 Configurar Nginx como Reverse Proxy

Crea `/etc/nginx/sites-available/clinica`:

```nginx
server {
    listen 80;
    server_name _;

    client_max_body_size 10M;

    location /static/ {
        alias /var/www/clinica/static/;
        expires 7d;
    }

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        proxy_read_timeout 120s;
    }
}
```

Activa el sitio:

```bash
sudo ln -sf /etc/nginx/sites-available/clinica /etc/nginx/sites-enabled/clinica
sudo rm -f /etc/nginx/sites-enabled/default
sudo nginx -t && sudo systemctl restart nginx
```

> **HTTPS opcional (si cuentas con dominio apuntando a la VM):**
> ```bash
> sudo apt install -y certbot python3-certbot-nginx
> sudo certbot --nginx -d tu-dominio.com
> ```
> Al activar HTTPS, cambia `FLASK_COOKIE_SECURE=true` en `.env` y reinicia `sudo systemctl restart clinica-flask.service`.

---

## Paso 4 — Publicación en `ubiquitous.udem.edu`

Según las credenciales institucionales asignadas por la materia en `ubiquitous.udem.edu`:

1. **Si `ubiquitous.udem.edu` aloja directamente la aplicación WSGI/Flask:**
   - Sube el código del repositorio (sin `.env`, sin `.venv/`, usando el paquete generado por `.\scripts\empaquetar_entrega.ps1`).
   - Crea el entorno virtual `python3 -m venv .venv && pip install -r requirements.txt`.
   - Configura las variables de entorno apuntando a **Cloud SQL** (o PostgreSQL local de `ubiquitous`) y a **MongoDB Atlas**.
   - Apunta el servidor WSGI / Passenger / Gunicorn a `wsgi:application`.
2. **Si `ubiquitous.udem.edu` publica el micrositio del proyecto (HTML/estático en `public_html`):**
   - Publica la portada del Equipo 01 con enlace directo a la URL pública de **Google Compute Engine**, repositorio GitHub, video demo y ficha técnica del sistema.

---

## Lista de Verificación Post-Despliegue

- [ ] `http://<IP-PUBLICA-GCP>/login` carga con estilos CSS y aviso clínico obligatorio.
- [ ] Login funcional para los 3 roles (`admin@clinica.com`, `paola.terapeuta@clinica.com`, `carlos.paciente@clinica.com` — cambiar contraseñas tras la evaluación).
- [ ] Dashboard Admin (`/`) muestra métricas activas de Cloud SQL y estado **Conectado** en las 4 colecciones de MongoDB Atlas.
- [ ] Tablero Ejecutivo (`/tablero`), Seguimiento Longitudinal (`/seguimiento/33`) y Bitácora (`/bitacoras`) renderizan todas las gráficas Highcharts sin errores de consola.
- [ ] Descargas de reportes (CSV, Excel, PDF) y ejecución de Pipeline ETL (`/etl/ejecutar`) funcionan y descargan correctamente.
- [ ] Auditoría (`/auditoria`) registra la IP real del cliente gracias a `ProxyFix` + `X-Real-IP` / `X-Forwarded-For`.
- [ ] El Administrador (`admin@clinica.com`) visualiza `/tablero` y `/reportes` anonimizados y queda bloqueado (`302`) en `/alertas`, `/reportes?vista=progreso`, `/reportes?vista=instrumentos` y `/bitacoras`.

---

## Paso 5 — Cierre de Evidencias de Nube y Empaquetado Final (Fase 7)

Una vez verificada la aplicación pública en Google Cloud Platform y `ubiquitous.udem.edu`:

1. Toma dos capturas de pantalla:
   - `gcp_consola.png`: Google Cloud Console mostrando Cloud SQL + Compute Engine activos.
   - `gcp_app_publica.png`: Navegador abriendo la aplicación pública en `/tablero` o `/`.
2. Incrusta ambas capturas en la Sección 21.3 del documento editable `.docx` (sin añadir URLs externas):
   ```powershell
   python scripts/insertar_capturas_gcp_docx.py ruta\gcp_consola.png ruta\gcp_app_publica.png
   ```
3. Regenera los archivos comprimidos limpios de entrega final:
   ```powershell
   .\scripts\empaquetar_entrega.ps1
   .\scripts\empaquetar_entrega.ps1 -SoloEsenciales
   ```
4. En el comentario de entrega individual de Blackboard (los 4 integrantes), pega las URLs activas de: repositorio GitHub, servidor público en GCP, publicación en `ubiquitous.udem.edu` y video demostrativo en YouTube (`<= 10 min`).
