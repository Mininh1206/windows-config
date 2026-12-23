# Hook de post-instalación de Windhawk: Despliegue de Mods y tema Synthex para el Explorador de Windows 11

$modsSource = "$env:ProgramData\Windhawk\ModsSource"
if (-not (Test-Path $modsSource)) {
    New-Item -ItemType Directory -Path $modsSource -Force | Out-Null
}

$localMods = Join-Path $PSScriptRoot "files\mods"
if (Test-Path $localMods) {
    Write-Host "[WINDHAWK] Desplegando mods activos en $modsSource..." -ForegroundColor Cyan
    Get-ChildItem -Path $localMods -Filter "*.wh.cpp" | ForEach-Object {
        Copy-Item -Path $_.FullName -Destination $modsSource -Force
        Write-Host "  -> Mod desplegado: $($_.Name)" -ForegroundColor Green
    }
}

# Inyectar configuración del tema Synthex Dark Editorial en Windows 11 File Explorer Styler
$synthexJsonPath = Join-Path $PSScriptRoot "files\synthex-file-explorer.json"
if (Test-Path $synthexJsonPath) {
    try {
        $modKey = "HKLM:\SOFTWARE\Windhawk\Engine\Mods\windows-11-file-explorer-styler"
        $settingsKey = "$modKey\Settings"
        if (-not (Test-Path $settingsKey)) {
            New-Item -Path $settingsKey -Force | Out-Null
        }

        $cfg = Get-Content -Path $synthexJsonPath -Raw -Encoding UTF8 | ConvertFrom-Json
        foreach ($prop in $cfg.PSObject.Properties) {
            if ($prop.Value -is [int] -or $prop.Value -is [long]) {
                Set-ItemProperty -Path $settingsKey -Name $prop.Name -Value ([int]$prop.Value) -Type DWord -Force
            } else {
                Set-ItemProperty -Path $settingsKey -Name $prop.Name -Value ([string]$prop.Value) -Type String -Force
            }
        }
        Set-ItemProperty -Path $modKey -Name "Disabled" -Value 0 -Type DWord -Force
        Set-ItemProperty -Path $modKey -Name "SettingsChangeTime" -Value ([int][DateTimeOffset]::UtcNow.ToUnixTimeSeconds()) -Type DWord -Force
        Write-Host "[WINDHAWK] Tema Synthex Dark Editorial aplicado en Windows 11 File Explorer Styler." -ForegroundColor Green
    } catch {
        Write-Warning "[WINDHAWK] No se pudo escribir en HKLM (requiere elevación): $_"
    }
}
