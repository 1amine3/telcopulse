
# ==========================================
# TelcoPulse - Google Cloud Bootstrap
# ==========================================

$ErrorActionPreference = "Stop"

# 1. Charger les variables depuis .env
$envFile = Join-Path (Split-Path $PSScriptRoot -Parent) ".env"
if (-not (Test-Path $envFile)) {
    throw "Le fichier .env est introuvable !"
}

Get-Content $envFile | ForEach-Object {
    $line = $_.Trim()

    # Ignorer les lignes vides et les commentaires
    if ($line -and -not $line.StartsWith("#")) {
        $parts = $line -split "=", 2

        if ($parts.Count -eq 2) {
            $key = $parts[0].Trim()
            $value = $parts[1].Trim().Trim('"').Trim("'")
            [Environment]::SetEnvironmentVariable($key, $value, "Process")
        }
    }
}

# 2. Récupérer les variables
$PROJECT = $env:GCP_PROJECT
$REGION  = $env:GCP_REGION
$BUCKET  = $env:RAW_BUCKET

# 3. Vérifier les variables
if (-not $PROJECT -or -not $REGION -or -not $BUCKET) {
    throw "Une ou plusieurs variables GCP sont manquantes dans .env"
}

Write-Host "====================================="
Write-Host " TelcoPulse - Initialisation GCP"
Write-Host "====================================="

Write-Host "Projet : $PROJECT"
Write-Host "Region : $REGION"
Write-Host "Bucket : $BUCKET"

# 4. Vérifier les outils nécessaires
if (-not (Get-Command gcloud -ErrorAction SilentlyContinue)) {
    throw "Google Cloud CLI (gcloud) n'est pas installe."
}

if (-not (Get-Command bq -ErrorAction SilentlyContinue)) {
    throw "BigQuery CLI (bq) n'est pas installe."
}

# 5. Configurer le projet GCP
Write-Host "`n[1/4] Configuration du projet..."

& gcloud config set project $PROJECT
if ($LASTEXITCODE -ne 0) { throw "Echec de configuration du projet." }

# 6. Creer le bucket Google Cloud Storage
Write-Host "`n[2/4] Creation du bucket GCS..."

& gcloud storage buckets create "gs://$BUCKET" `
    --project=$PROJECT `
    --location=$REGION `
    --uniform-bucket-level-access

if ($LASTEXITCODE -ne 0) { throw "Echec de creation du bucket." }

# 7. Creer les datasets BigQuery
Write-Host "`n[3/4] Creation du dataset bronze..."

& bq mk --dataset --location=$REGION "${PROJECT}:bronze"
if ($LASTEXITCODE -ne 0) { throw "Echec de creation du dataset bronze." }

Write-Host "`n[4/4] Creation des datasets silver et gold..."

& bq mk --dataset --location=$REGION "${PROJECT}:silver"
if ($LASTEXITCODE -ne 0) { throw "Echec de creation du dataset silver." }

& bq mk --dataset --location=$REGION "${PROJECT}:gold"
if ($LASTEXITCODE -ne 0) { throw "Echec de creation du dataset gold." }

Write-Host "`n====================================="
Write-Host " TelcoPulse : Initialisation terminee !"
Write-Host "====================================="
