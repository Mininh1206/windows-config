# Windows 11 Tweaks: Redirección de Carpetas de Datos/Usuario, Modo de Energía y Optimizaciones de Juego

Write-Host "════════════════════════════════════════════════════════════════════════" -ForegroundColor Cyan
Write-Host "       EJECUTANDO OPTIMIZACIONES DE WINDOWS 11 Y TWEAKS DE SISTEMA     " -ForegroundColor Cyan
Write-Host "════════════════════════════════════════════════════════════════════════" -ForegroundColor Cyan

# 1. Redirección y Localización de Carpetas de Usuario al disco de Datos
$dataDrive = if ($env:DRIVE_DATA -and (Test-Path "$($env:DRIVE_DATA)\")) { $env:DRIVE_DATA } elseif (Test-Path "A:\") { "A:" } else { $null }

if ($dataDrive) {
    $targetBase = "$dataDrive\Daniel"
    Write-Host "[CARPETAS] Configurando carpetas de usuario en $targetBase (rutas estándar en disco, visualización en español)..." -ForegroundColor Yellow
    
    # Mapeo de carpetas estándar en disco (inglés) y sus IDs de recursos localizados de Windows (shell32.dll)
    $folderDefs = @(
        @{ Name = "Documents"; ResId = "-21770"; Keys = @("Personal", "{F42EE2D3-909F-4907-8871-4C22FC0BF756}"); OldNames = @("Documentos") },
        @{ Name = "Downloads"; ResId = "-21798"; Keys = @("{374DE290-123F-4565-9164-39C4925E467B}", "{7D83EE9B-2244-4E70-B1F5-546DEB7AE3E6}"); OldNames = @("Descargas") },
        @{ Name = "Pictures";  ResId = "-21779"; Keys = @("My Pictures", "{0DDD015D-B06C-45D5-8C4C-F59713854639}"); OldNames = @("Imágenes", "ImÃ¡genes", "Imagenes") },
        @{ Name = "Music";     ResId = "-21790"; Keys = @("My Music", "{A0C69A99-21C8-4671-8703-7934162FBE1D}"); OldNames = @("Música", "MÃºsica", "Musica") },
        @{ Name = "Videos";    ResId = "-21782"; Keys = @("My Video", "{35286A68-3379-488F-91F8-204D33F03016}"); OldNames = @("Vídeos", "VÃ­deos", "Videos") },
        @{ Name = "Desktop";   ResId = "-21769"; Keys = @("Desktop", "{754AC886-DF64-4C3D-86B5-92960F72B550}"); OldNames = @("Escritorio") }
    )

    $userShellFolders = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders"
    $shellFolders = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Shell Folders"

    foreach ($f in $folderDefs) {
        $destPath = Join-Path $targetBase $f.Name
        if (-not (Test-Path $destPath)) {
            New-Item -ItemType Directory -Path $destPath -Force | Out-Null
        }

        # Migrar contenidos de posibles carpetas antiguas o corruptas
        foreach ($oldName in $f.OldNames) {
            $oldPath = Join-Path $targetBase $oldName
            if ((Test-Path $oldPath) -and ($oldPath -ne $destPath)) {
                try {
                    Get-ChildItem -Path $oldPath -Force -ErrorAction SilentlyContinue | ForEach-Object {
                        $targetItem = Join-Path $destPath $_.Name
                        if (-not (Test-Path $targetItem)) {
                            Move-Item -Path $_.FullName -Destination $destPath -Force -ErrorAction SilentlyContinue
                        }
                    }
                    # Si quedó vacía, eliminar la carpeta antigua
                    if ((Get-ChildItem -Path $oldPath -Force -ErrorAction SilentlyContinue | Measure-Object).Count -eq 0) {
                        Remove-Item -Path $oldPath -Force -Recurse -ErrorAction SilentlyContinue
                    }
                } catch {}
            }
        }

        # Configurar desktop.ini para visualización en español en Windows Explorer
        $iniPath = Join-Path $destPath "desktop.ini"
        $iniContent = "[.ShellClassInfo]`r`nLocalizedResourceName=@%SystemRoot%\system32\shell32.dll,$($f.ResId)`r`n[ViewState]`r`nMode=`r`nVid=`r`nFolderType=Generic`r`n"
        [System.IO.File]::WriteAllText($iniPath, $iniContent, [System.Text.Encoding]::Unicode)
        
        # Atributos: desktop.ini (Hidden + System), Directorio (ReadOnly para que Explorer lea desktop.ini)
        & attrib.exe +h +s "$iniPath" 2>$null | Out-Null
        & attrib.exe +r "$destPath" 2>$null | Out-Null

        # Registrar en User Shell Folders y Shell Folders
        foreach ($regKey in $f.Keys) {
            Set-ItemProperty -Path $userShellFolders -Name $regKey -Value $destPath -Type ExpandString -Force -ErrorAction SilentlyContinue
            if (Test-Path $shellFolders) {
                Set-ItemProperty -Path $shellFolders -Name $regKey -Value $destPath -Type String -Force -ErrorAction SilentlyContinue
            }
        }
    }

    # Notificar al subsistema Shell de Windows de la actualización de rutas
    try {
        $code = @'
        [System.Runtime.InteropServices.DllImport("shell32.dll")]
        public static extern void SHChangeNotify(int wEventId, int uFlags, IntPtr dwItem1, IntPtr dwItem2);
'@
        $type = Add-Type -MemberDefinition $code -Name "ShellNotifyWin" -Namespace "Win32Native" -PassThru -ErrorAction SilentlyContinue
        if ($type) {
            [Win32Native.ShellNotifyWin]::SHChangeNotify(0x08000000, 0, [IntPtr]::Zero, [IntPtr]::Zero)
        }
    } catch {}

    Write-Host "  -> Carpetas de usuario configuradas y localizadas con éxito." -ForegroundColor Green
} else {
    Write-Host "[CARPETAS] No se detectó unidad dedicada de datos. Omitiendo redirección de carpetas de usuario." -ForegroundColor Gray
}

# 2. Plan de Energía: Máximo Rendimiento (Ultimate Performance) o Alto Rendimiento
Write-Host "[ENERGÍA] Configurando Plan de Energía de Máximo Rendimiento..." -ForegroundColor Yellow
$ultimateGuid = "e9a42b02-d5df-448d-aa00-03f14749eb61"
$highPerfGuid = "8c5e7fda-e8bf-4a96-9a85-a6e23a8c635c"

try {
    $schemes = & powercfg /list 2>$null
    if ($schemes -notmatch $ultimateGuid) {
        $null = & powercfg -duplicatescheme $ultimateGuid 2>$null
    }
    $null = & powercfg /setactive $ultimateGuid 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "  -> Plan 'Ultimate Performance' activado." -ForegroundColor Green
    } else {
        $null = & powercfg /setactive $highPerfGuid 2>$null
        if ($LASTEXITCODE -eq 0) {
            Write-Host "  -> Plan 'High Performance' activado (entorno sin soporte de Ultimate Performance)." -ForegroundColor Green
        } else {
            Write-Host "  -> Manteniendo plan de energía predeterminado del sistema." -ForegroundColor Gray
        }
    }
} catch {
    Write-Host "  -> Manteniendo plan de energía predeterminado del sistema." -ForegroundColor Gray
}

# 3. Optimizaciones para Juegos (Game Mode & GPU Scheduling)
Write-Host "[GAMING] Aplicando optimizaciones para Gaming (Game Mode & HAGS)..." -ForegroundColor Yellow
try {
    if (-not (Test-Path "HKCU:\Software\Microsoft\GameBar")) {
        New-Item -Path "HKCU:\Software\Microsoft\GameBar" -Force | Out-Null
    }
    Set-ItemProperty -Path "HKCU:\Software\Microsoft\GameBar" -Name "AutoGameModeEnabled" -Value 1 -Type DWord -Force
    
    # HAGS (Hardware Accelerated GPU Scheduling)
    if (Test-Path "HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers") {
        Set-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\GraphicsDrivers" -Name "HwSchMode" -Value 2 -Type DWord -Force
    }
    Write-Host "  -> Modo Juego y Programación de GPU por Hardware habilitados." -ForegroundColor Green
} catch {
    Write-Warning "  -> No se pudieron aplicar algunas claves de Gaming: $_"
}

# 4. Optimización de UI y Búsqueda
Write-Host "[UI] Deshabilitando sugerencias de Bing y telemetría en Menú Inicio..." -ForegroundColor Yellow
try {
    $searchKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Search"
    if (-not (Test-Path $searchKey)) {
        New-Item -Path $searchKey -Force | Out-Null
    }
    Set-ItemProperty -Path $searchKey -Name "BingSearchEnabled" -Value 0 -Type DWord -Force
    Set-ItemProperty -Path $searchKey -Name "CortanaConsent" -Value 0 -Type DWord -Force
    Write-Host "  -> Búsqueda web en menú inicio deshabilitada para mayor fluidez." -ForegroundColor Green
} catch {
    Write-Warning "  -> Aviso al configurar Search: $_"
}

Write-Host "════════════════════════════════════════════════════════════════════════" -ForegroundColor Cyan
