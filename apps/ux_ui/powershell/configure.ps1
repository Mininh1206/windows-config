# Hook de configuracion para PowerShell 7 y Terminal Environment

Write-Host "[POWERSHELL] Configurando entorno, modulos y terminal..." -ForegroundColor Cyan

# 0. Despliegue dual del perfil en $HOME\Documents\PowerShell si Documents esta redirigido
try {
    $profileSrc = Join-Path (Join-Path (Get-Location).Path "files") "Microsoft.PowerShell_profile.ps1"
    $localPsDir = Join-Path $env:USERPROFILE "Documents\PowerShell"
    if (Test-Path $profileSrc) {
        if (-not (Test-Path $localPsDir)) {
            New-Item -ItemType Directory -Path $localPsDir -Force | Out-Null
        }
        Copy-Item -Path $profileSrc -Destination (Join-Path $localPsDir "Microsoft.PowerShell_profile.ps1") -Force
    }
} catch {
    Write-Warning "Aviso: No se pudo espejar el perfil de PowerShell en USERPROFILE: $_"
}

# 1. Asegurar instalacion del modulo Terminal-Icons
try {
    if (-not (Get-Module -ListAvailable -Name Terminal-Icons)) {
        Write-Host "  -> Instalando modulo Terminal-Icons..." -ForegroundColor Gray
        Install-Module -Name Terminal-Icons -Scope CurrentUser -Force -SkipPublisherCheck -ErrorAction SilentlyContinue
    }
} catch {
    Write-Warning "Aviso: No se pudo instalar el modulo Terminal-Icons: $_"
}

# 2. Inyectar la fuente MesloLGM Nerd Font en el perfil de PowerShell 7 y defaults de Windows Terminal
try {
    $wtPackages = Get-ChildItem "$env:LOCALAPPDATA\Packages" -Filter "Microsoft.WindowsTerminal*" -Directory -ErrorAction SilentlyContinue
    foreach ($pkg in $wtPackages) {
        $localState = Join-Path $pkg.FullName "LocalState"
        if (-not (Test-Path $localState)) {
            New-Item -ItemType Directory -Path $localState -Force | Out-Null
        }
        $settingsJson = Join-Path $localState "settings.json"
        $json = $null
        if (Test-Path $settingsJson) {
            try {
                $raw = Get-Content -Path $settingsJson -Raw -Encoding UTF8
                $json = ConvertFrom-Json -InputObject $raw -Depth 20
            } catch {}
        }
        if (-not $json) {
            $json = [PSCustomObject]@{
                '$schema' = "https://aka.ms/terminal-profiles-schema"
                profiles = [PSCustomObject]@{
                    defaults = [PSCustomObject]@{
                        font = [PSCustomObject]@{ face = "MesloLGM Nerd Font" }
                    }
                    list = @(
                        [PSCustomObject]@{
                            guid = "{574e775e-4f2a-5b96-ac1e-a2962a402336}"
                            name = "PowerShell 7"
                            commandline = "pwsh.exe"
                            font = [PSCustomObject]@{ face = "MesloLGM Nerd Font" }
                            hidden = $false
                        }
                    )
                }
                defaultProfile = "{574e775e-4f2a-5b96-ac1e-a2962a402336}"
            }
            $json | ConvertTo-Json -Depth 20 | Set-Content -Path $settingsJson -Encoding UTF8 -Force
            Write-Host "  -> Windows Terminal inicializado con perfil PowerShell 7 y fuente 'MesloLGM Nerd Font'." -ForegroundColor Green
        } else {
            $modified = $false
            if (-not $json.profiles) {
                $json | Add-Member -NotePropertyName "profiles" -NotePropertyValue ([PSCustomObject]@{}) -Force
            }
            if (-not $json.profiles.defaults) {
                $json.profiles | Add-Member -NotePropertyName "defaults" -NotePropertyValue ([PSCustomObject]@{ font = [PSCustomObject]@{ face = "MesloLGM Nerd Font" } }) -Force
                $modified = $true
            } elseif (-not $json.profiles.defaults.font -or $json.profiles.defaults.font.face -ne "MesloLGM Nerd Font") {
                $json.profiles.defaults | Add-Member -NotePropertyName "font" -NotePropertyValue ([PSCustomObject]@{ face = "MesloLGM Nerd Font" }) -Force
                $modified = $true
            }
            if ($json.profiles.list) {
                foreach ($prof in $json.profiles.list) {
                    if ($prof.source -like "*PowershellCore*" -or $prof.name -match "^PowerShell(\s+7)?$" -or ($prof.commandline -and $prof.commandline -like "*pwsh*")) {
                        if (-not $prof.font) {
                            $prof | Add-Member -NotePropertyName "font" -NotePropertyValue ([PSCustomObject]@{ face = "MesloLGM Nerd Font" }) -Force
                            $modified = $true
                        } elseif ($prof.font.face -ne "MesloLGM Nerd Font") {
                            $prof.font.face = "MesloLGM Nerd Font"
                            $modified = $true
                        }
                        if ($prof.guid -and (-not $json.defaultProfile -or $json.defaultProfile -ne $prof.guid)) {
                            $json.defaultProfile = $prof.guid
                            $modified = $true
                        }
                    }
                }
            }
            if ($modified) {
                $json | ConvertTo-Json -Depth 20 | Set-Content -Path $settingsJson -Encoding UTF8 -Force
                Write-Host "  -> Fuente 'MesloLGM Nerd Font' y perfil PowerShell 7 actualizados en Windows Terminal." -ForegroundColor Green
            }
        }
    }
} catch {
    Write-Warning "Aviso: No se pudo actualizar la configuracion de fuentes en Windows Terminal: $_"
}
