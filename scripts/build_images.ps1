param(
    [string]$ProjectId = "telcopulse-dev",
    [string]$Region = "europe-west1",
    [string]$Tag = "v1"
)

$ErrorActionPreference = "Stop"
$Repo = "$Region-docker.pkg.dev/$ProjectId/telcopulse"

Write-Host "=== Build & Push source-api:$Tag ==="
gcloud builds submit source_api --tag "$Repo/source-api:$Tag"
if ($LASTEXITCODE -ne 0) { throw "Build source-api failed" }

Write-Host "=== Build & Push collect:$Tag ==="
New-Item -ItemType Directory -Path collect\config -Force | Out-Null
Copy-Item config\pipeline.yaml collect\config\pipeline.yaml -Force

try {
    gcloud builds submit collect --tag "$Repo/collect:$Tag"
    if ($LASTEXITCODE -ne 0) { throw "Build collect failed" }
}
finally {
    Remove-Item collect\config -Recurse -Force -ErrorAction SilentlyContinue
}

Write-Host "Images publiées avec succès dans $Repo"