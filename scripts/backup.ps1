<#  Copia de seguridad en caliente de la base SQLite (comprimida, con retención 14 diarias + 8 semanales).
    Opcional: -CopyTo "D:\Respaldo" para dejar además una copia en otra unidad. #>
param([string]$CopyTo)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$env:PYTHONPATH = $Root
$out = & .\.venv\Scripts\python.exe -c "import json; from backend.services.backup import run_backup; print(json.dumps(run_backup()))"
Write-Host $out
if ($CopyTo) {
  $file = ($out | ConvertFrom-Json).archivo
  New-Item -ItemType Directory -Force -Path $CopyTo | Out-Null
  Copy-Item $file $CopyTo
  Write-Host "Copia adicional en $CopyTo"
}
