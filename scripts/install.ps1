<#
  WIDE RADAR - instalación en Windows 10/11 (sin Docker).
  Uso:  powershell -ExecutionPolicy Bypass -File scripts\install.ps1 [-WithOllama] [-RegisterTasks]
  Instala Python 3.12 y Node.js LTS con winget si faltan, crea el entorno virtual,
  compila el frontend, crea .env y la base de datos. No descarga nada pago.
#>
param([switch]$WithOllama, [switch]$RegisterTasks)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

function Need($cmd) { return -not (Get-Command $cmd -ErrorAction SilentlyContinue) }
function Step($msg) { Write-Host "==> $msg" -ForegroundColor Cyan }

if (Need "winget") { throw "Falta winget (App Installer de Microsoft Store). Instalalo y volvé a ejecutar." }

Step "Python 3.12"
if ((Need "py") -and (Need "python")) {
  winget install -e --id Python.Python.3.12 --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
$Py = if (Get-Command py -ErrorAction SilentlyContinue) { "py -3" } else { "python" }

Step "Node.js LTS (solo para compilar la interfaz)"
if (Need "npm") {
  winget install -e --id OpenJS.NodeJS.LTS --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}

Step "Entorno virtual y dependencias Python"
if (-not (Test-Path ".venv")) { Invoke-Expression "$Py -m venv .venv" }
& .\.venv\Scripts\python.exe -m pip install --upgrade pip
& .\.venv\Scripts\python.exe -m pip install -r requirements.txt

Step "Interfaz web"
Push-Location frontend
npm ci
npm run build
Pop-Location

Step "Configuración (.env)"
foreach ($d in "data", "logs", "backups") { New-Item -ItemType Directory -Force -Path $d | Out-Null }
if (-not (Test-Path ".env")) {
  Copy-Item ".env.example" ".env"
  Write-Host "Se creó .env a partir de .env.example. Las claves opcionales (DENUE, Mercado Público, Hunter) se cargan ahí."
}

Step "Base de datos (SQLite + migraciones)"
$env:PYTHONPATH = $Root
& .\.venv\Scripts\python.exe -c "from backend.main import init_db; init_db(); print('Base lista')"

if ($WithOllama) {
  Step "Ollama (IA local, opcional)"
  if (Need "ollama") { winget install -e --id Ollama.Ollama --accept-source-agreements --accept-package-agreements }
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
  $model = (Select-String -Path .env -Pattern "^WR_OLLAMA_MODEL=(.+)$").Matches.Groups[1].Value
  if (-not $model) { $model = "qwen3:4b" }
  ollama pull $model
}

if ($RegisterTasks) {
  Step "Tareas programadas de Windows"
  $ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
  $start = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Root\scripts\start.ps1`" -NoBrowser"
  Register-ScheduledTask -TaskName "WideRadar-Inicio" -Action $start -Trigger (New-ScheduledTaskTrigger -AtLogOn) `
    -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0) -Force | Out-Null
  $bk = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Root\scripts\backup.ps1`""
  Register-ScheduledTask -TaskName "WideRadar-Backup" -Action $bk -Trigger (New-ScheduledTaskTrigger -Daily -At 3am) `
    -Settings (New-ScheduledTaskSettingsSet -StartWhenAvailable) -Force | Out-Null
  Write-Host "Registradas: WideRadar-Inicio (al iniciar sesión) y WideRadar-Backup (diario 03:00, o al encender si se perdió)."
}

Write-Host ""
Write-Host "Instalación completa. Ejecutá scripts\start.ps1 y abrí http://127.0.0.1:8765" -ForegroundColor Green
Write-Host "La primera vez la aplicación pide crear el usuario administrador."
