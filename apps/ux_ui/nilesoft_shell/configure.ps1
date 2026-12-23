# Hook post-instalación de Nilesoft Shell: Despliegue de scripts personalizados y registro del menú contextual

$nilesoftDir = "$env:ProgramFiles\Nilesoft Shell"
$scriptsSrc = Join-Path $PSScriptRoot "files\scripts"
$scriptsDest = Join-Path $nilesoftDir "scripts"

if (Test-Path $scriptsSrc) {
    if (-not (Test-Path $scriptsDest)) {
        New-Item -ItemType Directory -Path $scriptsDest -Force | Out-Null
    }
    Write-Host "[NILESOFT SHELL] Desplegando scripts personalizados en $scriptsDest..." -ForegroundColor Cyan
    Copy-Item -Path "$scriptsSrc\*" -Destination $scriptsDest -Recurse -Force
    Write-Host "  -> Scripts de Desarrollo, Ciberseguridad y Acciones Forzadas desplegados." -ForegroundColor Green
}

$shellExe = Join-Path $nilesoftDir "shell.exe"
if (Test-Path $shellExe) {
    Write-Host "[NILESOFT SHELL] Registrando menú contextual con estética Synthex..." -ForegroundColor Cyan
    Start-Process -FilePath $shellExe -ArgumentList "-r" -Wait -NoNewWindow
    Write-Host "  -> Menú contextual registrado correctamente." -ForegroundColor Green
}
