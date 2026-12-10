<#  Inicia WIDE RADAR en segundo plano (solo escucha en 127.0.0.1). #>
param([switch]$NoBrowser)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
$PidFile = Join-Path $Root "data\wideradar.pid"
New-Item -ItemType Directory -Force -Path data, logs | Out-Null

if (Test-Path $PidFile) {
  $old = Get-Content $PidFile -ErrorAction SilentlyContinue
  if ($old -and (Get-Process -Id $old -ErrorAction SilentlyContinue)) { Write-Host "WIDE RADAR ya está corriendo (PID $old)."; exit 0 }
}
# Ollama es opcional: si está instalado y no corre, se inicia; si no, se usan reglas determinísticas.
# Corriendo como SYSTEM (inicio automático del servidor) no se inicia Ollama: sus modelos están en el perfil del usuario.
# Ollama arranca solo cuando el usuario inicia sesión; mientras tanto la app usa reglas.
$isSystem = [Security.Principal.WindowsIdentity]::GetCurrent().IsSystem
if (-not $isSystem -and (Get-Command ollama -ErrorAction SilentlyContinue) -and -not (Get-Process ollama -ErrorAction SilentlyContinue)) {
  Start-Process ollama -ArgumentList "serve" -WindowStyle Hidden
}
$env:PYTHONPATH = $Root
$p = Start-Process -FilePath "$Root\.venv\Scripts\python.exe" -ArgumentList "-m", "backend.main" -WorkingDirectory $Root `
  -WindowStyle Hidden -PassThru -RedirectStandardOutput "$Root\logs\server.out" -RedirectStandardError "$Root\logs\server.err"
$p.Id | Set-Content $PidFile
$port = (Select-String -Path .env -Pattern "^WR_PORT=(\d+)" -ErrorAction SilentlyContinue).Matches.Groups[1].Value
if (-not $port) { $port = 8765 }
for ($i = 0; $i -lt 30; $i++) {
  try { Invoke-RestMethod "http://127.0.0.1:$port/api/health" -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep 1 }
}
Write-Host "WIDE RADAR iniciado (PID $($p.Id)) en http://127.0.0.1:$port"
if (-not $NoBrowser) { Start-Process "http://127.0.0.1:$port" }
