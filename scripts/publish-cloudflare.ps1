<#
  Publica WIDE RADAR en internet desde esta PC con Cloudflare Tunnel (gratis, HTTPS, sin abrir puertos).
  Requisitos: haber corrido scripts\install.ps1, y un túnel creado en el panel de Cloudflare Zero Trust
  (ver docs\DEPLOY_CLOUDFLARE.md) con su token.

  Uso (PowerShell como Administrador):
    powershell -ExecutionPolicy Bypass -File scripts\publish-cloudflare.ps1 -Domain radar.widecreative.ai -Token <TOKEN> -Admin tu@widecreative.ai
#>
param(
  [Parameter(Mandatory = $true)][string]$Domain,
  [Parameter(Mandatory = $true)][string]$Token,
  [string]$Admin
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root
function Step($m) { Write-Host "==> $m" -ForegroundColor Cyan }

$isAdmin = ([Security.Principal.WindowsPrincipal][Security.Principal.WindowsIdentity]::GetCurrent()).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
if (-not $isAdmin) { throw "Abrí PowerShell como Administrador (clic derecho > Ejecutar como administrador)." }
if (-not (Test-Path ".venv\Scripts\python.exe")) { throw "Primero corré scripts\install.ps1" }

Step "Configuración para publicar (.env)"
if (-not (Test-Path ".env")) { Copy-Item ".env.example" ".env" }
$envText = Get-Content ".env" -Raw
function SetVar([string]$k, [string]$v) {
  if ($script:envText -match "(?m)^$k=") { $script:envText = [regex]::Replace($script:envText, "(?m)^$k=.*$", "$k=$v") }
  else { $script:envText = $script:envText.TrimEnd() + "`r`n$k=$v`r`n" }
}
SetVar "WR_HOST" "127.0.0.1"
SetVar "WR_PUBLIC_MODE" "true"
SetVar "WR_PUBLIC_URL" "https://$Domain"
SetVar "WR_FORWARDED_ALLOW_IPS" "127.0.0.1"
SetVar "WR_REGISTRATION_ENABLED" "true"
if ($envText -notmatch "(?m)^WR_ALLOWED_EMAIL_DOMAINS=.+") { SetVar "WR_ALLOWED_EMAIL_DOMAINS" "widecreative.ai" }
[IO.File]::WriteAllText((Join-Path $Root ".env"), $envText, (New-Object Text.UTF8Encoding($false)))
# El .env tiene credenciales: solo lo lee esta cuenta, SYSTEM y administradores
icacls ".env" /inheritance:r /grant:r "$($env:USERNAME):(R,W)" "*S-1-5-18:(R)" "*S-1-5-32-544:(F)" 2>$null | Out-Null

Step "Cloudflared (conector del túnel)"
if (-not (Get-Command cloudflared -ErrorAction SilentlyContinue)) {
  winget install -e --id Cloudflare.cloudflared --accept-source-agreements --accept-package-agreements
  $env:Path = [Environment]::GetEnvironmentVariable("Path", "Machine") + ";" + [Environment]::GetEnvironmentVariable("Path", "User")
}
$svc = Get-Service -Name cloudflared -ErrorAction SilentlyContinue
if ($svc) { cloudflared service uninstall | Out-Null; Start-Sleep 2 }
cloudflared service install $Token
Start-Sleep 3
Get-Service cloudflared | Format-Table Status, Name -AutoSize

Step "Inicio automático al encender la PC (sin iniciar sesión)"
$ps = "$env:SystemRoot\System32\WindowsPowerShell\v1.0\powershell.exe"
$act = New-ScheduledTaskAction -Execute $ps -Argument "-NoProfile -WindowStyle Hidden -ExecutionPolicy Bypass -File `"$Root\scripts\start.ps1`" -NoBrowser"
Register-ScheduledTask -TaskName "WideRadar-Servidor" -Action $act -Trigger (New-ScheduledTaskTrigger -AtStartup) -User "SYSTEM" -RunLevel Highest `
  -Settings (New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit 0 -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1)) -Force | Out-Null
Unregister-ScheduledTask -TaskName "WideRadar-Inicio" -Confirm:$false -ErrorAction SilentlyContinue

Step "Evitar que la PC se suspenda (enchufada)"
powercfg /change standby-timeout-ac 0
powercfg /change hibernate-timeout-ac 0

Step "Reiniciar la app con la configuración nueva"
& "$Root\scripts\stop.ps1"
& "$Root\scripts\start.ps1" -NoBrowser

if ($Admin) {
  Step "Administrador"
  $env:PYTHONPATH = $Root
  & .\.venv\Scripts\python.exe -m backend.cli create-admin $Admin
}

Write-Host ""
Write-Host "Listo: https://$Domain" -ForegroundColor Green
Write-Host "El primer acceso puede tardar 1-2 minutos mientras Cloudflare activa el nombre."
Write-Host "Email para confirmar cuentas: completá WR_SMTP_* en .env y reiniciá (stop.ps1 + start.ps1). Ver docs\DEPLOY_CLOUDFLARE.md"
