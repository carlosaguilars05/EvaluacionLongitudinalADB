<#
.SYNOPSIS
    Empaqueta el proyecto Sistema de Gestión Clínica (Equipo 01) en archivos .zip (y .tar.gz)
    limpios, excluyendo estrictamente secretos (.env) y artefactos temporales.
.PARAMETER SoloEsenciales
    Si se especifica, genera únicamente `dist\Equipo01_WebApp_Esencial.zip` con los 40 archivos
    estrictamente necesarios para levantar y operar la página web en producción o local.
.EXAMPLE
    .\scripts\empaquetar_entrega.ps1
    .\scripts\empaquetar_entrega.ps1 -SoloEsenciales
#>

param(
    [switch]$SoloEsenciales
)

$ErrorActionPreference = "Stop"

$Root = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$DistDir = Join-Path $Root "dist"

if ($SoloEsenciales) {
    $StageName = "Equipo01_WebApp_Esencial"
} else {
    $StageName = "Equipo01_SistemaGestionClinica_EntregaFinal"
}

$StageDir = Join-Path $DistDir $StageName
$ZipPath = Join-Path $DistDir "$StageName.zip"
$TarPath = Join-Path $DistDir "$StageName.tar.gz"

$ExcludedDirs = @(
    ".git",
    ".venv",
    "venv",
    "__pycache__",
    ".pytest_cache",
    "dist",
    ".vscode",
    ".idea",
    ".agents",
    "Videos"
)

$ExcludedFilePatterns = @(
    "*.zip",
    "*.tar.gz",
    "*.pyc",
    "*.pyo",
    "*.log",
    "*.tmp",
    "*.bak",
    ".env",
    ".env.local",
    ".env.*.local",
    ".DS_Store",
    "Thumbs.db",
    "~$*",
    "AGENTS.md",
    "CONTEXTO_AUDITORIA_RUBRICA_E_INSTRUCCIONES.md",
    "DOCUMENTACION_FINAL_EQUIPO01.md",
    "Guion_Video_Demo_Equipo01.pdf"
)

if ($SoloEsenciales) {
    Write-Host "=== Empaquetando Versión Esencial de la Web App — Equipo 01 ===" -ForegroundColor Cyan
} else {
    Write-Host "=== Empaquetando Entrega Final Completa — Equipo 01 ===" -ForegroundColor Cyan
}

# 1. Preparar directorio de salida limpio
if (Test-Path $StageDir) { Remove-Item -Recurse -Force $StageDir }
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }
if (-not $SoloEsenciales -and (Test-Path $TarPath)) { Remove-Item -Force $TarPath }
New-Item -ItemType Directory -Path $StageDir -Force | Out-Null

# 2. Copiar únicamente archivos permitidos respetando exclusiones de seguridad
$CopiedCount = 0

if ($SoloEsenciales) {
    $EssentialRelativePaths = @(
        "app.py",
        "wsgi.py",
        "mongo_db.py",
        "clinica_soap.py",
        "reportes_export.py",
        "requirements.txt",
        ".env.example",
        "backup_BD.sql",
        "etl/__init__.py",
        "etl/pipeline_clinico.py",
        "etl/output/.gitkeep",
        "static/css/estilos.css"
    )
    foreach ($tpl in (Get-ChildItem -Path (Join-Path $Root "templates") -Filter "*.html" -File | Sort-Object Name)) {
        $EssentialRelativePaths += "templates/$($tpl.Name)"
    }

    foreach ($relPath in $EssentialRelativePaths) {
        $srcFile = Join-Path $Root $relPath
        if (-not (Test-Path $srcFile)) {
            throw "Falta archivo esencial requerido: $relPath"
        }
        $destFile = Join-Path $StageDir $relPath
        $destParent = Split-Path -Parent $destFile
        if (-not (Test-Path $destParent)) {
            New-Item -ItemType Directory -Path $destParent -Force | Out-Null
        }
        Copy-Item -Path $srcFile -Destination $destFile -Force
        $CopiedCount++
    }
} else {
    $AllFiles = Get-ChildItem -Path $Root -Recurse -Force -File

    foreach ($file in $AllFiles) {
        $relPath = $file.FullName.Substring($Root.Length).TrimStart('\', '/')
        $parts = $relPath -split '[\\/]'

        # Excluir directorios prohibidos en cualquier nivel
        $skipDir = $false
        foreach ($p in $parts[0..([Math]::Max(0, $parts.Length - 2))]) {
            if ($ExcludedDirs -contains $p) {
                $skipDir = $true
                break
            }
        }
        if ($skipDir) { continue }

        # Excluir salidas generadas dentro de etl/output excepto .gitkeep
        if ($relPath -match '^etl[\\/]output[\\/]' -and $file.Name -ne ".gitkeep") {
            continue
        }

        # Excluir archivos prohibidos / secretos
        $skipFile = $false
        foreach ($pat in $ExcludedFilePatterns) {
            if ($file.Name -like $pat) {
                $skipFile = $true
                break
            }
        }
        if ($skipFile) { continue }

        $destFile = Join-Path $StageDir $relPath
        $destParent = Split-Path -Parent $destFile
        if (-not (Test-Path $destParent)) {
            New-Item -ItemType Directory -Path $destParent -Force | Out-Null
        }
        Copy-Item -Path $file.FullName -Destination $destFile -Force
        $CopiedCount++
    }
}

# 3. Verificación de seguridad anti-secretos y limpieza antes de comprimir
$LeakedEnv = Get-ChildItem -Path $StageDir -Recurse -Force -File | Where-Object {
    $_.Name -eq ".env" -or $_.Name -like ".env.*.local" -or $_.Name -eq ".env.local" -or $_.Name -eq "AGENTS.md" -or $_.Name -like "~`$*"
}
if ($LeakedEnv) {
    Remove-Item -Recurse -Force $StageDir
    throw "ABORTADO POR SEGURIDAD: Se detectó un archivo prohibido (.env, AGENTS.md o temporal Word) dentro del paquete."
}

# 4. Generar .zip (y .tar.gz en modo completo)
Compress-Archive -Path $StageDir -DestinationPath $ZipPath -Force

if (-not $SoloEsenciales) {
    if (Get-Command tar -ErrorAction SilentlyContinue) {
        Push-Location $DistDir
        try {
            tar -czf "$StageName.tar.gz" $StageName
        } finally {
            Pop-Location
        }
    } else {
        Write-Warning "Comando 'tar' no encontrado; se generó únicamente el archivo .zip."
    }
}

# Limpiar carpeta temporal de staging
Remove-Item -Recurse -Force $StageDir

Write-Host "[OK] Archivos incluidos : $CopiedCount (0 secretos .env incluidos)" -ForegroundColor Green
if (Test-Path $ZipPath) {
    $zipSizeKB = [Math]::Round((Get-Item $ZipPath).Length / 1KB, 1)
    Write-Host "  -> ZIP    : $ZipPath ($zipSizeKB KB)" -ForegroundColor Green
}
if (-not $SoloEsenciales -and (Test-Path $TarPath)) {
    $tarSizeKB = [Math]::Round((Get-Item $TarPath).Length / 1KB, 1)
    Write-Host "  -> TAR.GZ : $TarPath ($tarSizeKB KB)" -ForegroundColor Green
}
