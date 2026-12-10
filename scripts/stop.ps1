<#  Detiene WIDE RADAR. Los trabajos en curso quedan guardados y se reanudan al próximo inicio. #>
$Root = Split-Path -Parent $PSScriptRoot
$PidFile = Join-Path $Root "data\wideradar.pid"
if (-not (Test-Path $PidFile)) { Write-Host "WIDE RADAR no está corriendo."; exit 0 }
$id = Get-Content $PidFile
$proc = Get-Process -Id $id -ErrorAction SilentlyContinue
if ($proc) { Stop-Process -Id $id; Write-Host "WIDE RADAR detenido (PID $id)." } else { Write-Host "El proceso ya no existía." }
Remove-Item $PidFile -ErrorAction SilentlyContinue
