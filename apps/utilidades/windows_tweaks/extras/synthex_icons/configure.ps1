# Extra: Synthex Minimal Explorer Icons & Overlays (100% reversible, sin modificar DLLs del sistema)

Write-Host "[SYNTHEX ICONS] Instalando pack de iconos minimalistas Synthex Dark Editorial..." -ForegroundColor Cyan

$iconsSrc = Join-Path $PSScriptRoot "files\icons"
$iconsDir = Join-Path $env:LOCALAPPDATA "SynthexIcons"

if (-not (Test-Path $iconsSrc)) {
    Write-Warning "[SYNTHEX ICONS] No se encontró la carpeta de iconos en $iconsSrc."
    return
}

New-Item -ItemType Directory -Path $iconsDir -Force | Out-Null
$iconCount = (Get-ChildItem -Path $iconsSrc -Filter "*.ico").Count
Copy-Item -Path "$iconsSrc\*.ico" -Destination $iconsDir -Force
Write-Host "  -> $iconCount iconos .ico instalados en $iconsDir." -ForegroundColor Green

# 1. Shell Icons (carpetas genéricas y unidades) en HKLM
$shellIconsKey = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Shell Icons"
try {
    if (-not (Test-Path $shellIconsKey)) { New-Item -Path $shellIconsKey -Force | Out-Null }
    Set-ItemProperty -Path $shellIconsKey -Name "3" -Value "$iconsDir\folder-default.ico,0" -Type String -Force
    Set-ItemProperty -Path $shellIconsKey -Name "4" -Value "$iconsDir\folder-open.ico,0" -Type String -Force
    Set-ItemProperty -Path $shellIconsKey -Name "7" -Value "$iconsDir\drive-removable.ico,0" -Type String -Force
    Set-ItemProperty -Path $shellIconsKey -Name "8" -Value "$iconsDir\drive-local.ico,0" -Type String -Force

    # DriveIcons dinámicos para las unidades presentes
    $driveLetters = @()
    Get-PSDrive -PSProvider FileSystem | Where-Object { $_.Name.Length -eq 1 } | ForEach-Object {
        $letter = $_.Name.ToUpper()
        $driveLetters += $letter
        $driveKey = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\DriveIcons\$letter\DefaultIcon"
        if (-not (Test-Path $driveKey)) { New-Item -Path $driveKey -Force | Out-Null }
        $ico = if ($letter -eq "C") {
            "$iconsDir\drive-system.ico,0"
        } else {
            $di = [System.IO.DriveInfo]::new("$letter`:\")
            if ($di.DriveType -eq [System.IO.DriveType]::Removable) {
                "$iconsDir\drive-removable.ico,0"
            } else {
                "$iconsDir\drive-local.ico,0"
            }
        }
        Set-ItemProperty -Path $driveKey -Name "(default)" -Value $ico -Type String -Force
    }
    Write-Host "  -> Shell Icons y DriveIcons aplicados ($($driveLetters -join ', '))." -ForegroundColor Green
} catch {
    Write-Warning "  -> No se pudieron escribir claves HKLM (requiere Administrador): $_"
}

# 2. CLSIDs de usuario (HKCU): Escritorio, Documentos (pestaña + lateral), Inicio, Galería, Este equipo, Red y OneDrive dinámico
$hkcuClsids = @(
    @{ Path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}\DefaultIcon"; Icon = "$iconsDir\folder-desktop.ico,0" },
    @{ Path = "HKCU:\Software\Classes\CLSID\{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}\DefaultIcon"; Icon = "$iconsDir\folder-desktop.ico,0" },
    @{ Path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{d3162b92-9365-467a-956b-92703aca08af}\DefaultIcon"; Icon = "$iconsDir\folder-documents.ico,0" },
    @{ Path = "HKCU:\Software\Classes\CLSID\{d3162b92-9365-467a-956b-92703aca08af}\DefaultIcon"; Icon = "$iconsDir\folder-documents.ico,0" },
    @{ Path = "HKCU:\Software\Classes\CLSID\{A8CDFF1C-4878-43be-B5FD-F8091C1C60D0}\DefaultIcon"; Icon = "$iconsDir\folder-documents.ico,0" },
    @{ Path = "HKCU:\Software\Classes\CLSID\{f874310e-b6b7-47dc-bc84-b9e6b38f5903}\DefaultIcon"; Icon = "$iconsDir\system-home.ico,0" },
    @{ Path = "HKCU:\Software\Classes\CLSID\{e88865ea-0e1c-4e20-9aa6-edcd0212c87c}\DefaultIcon"; Icon = "$iconsDir\system-gallery.ico,0" },
    @{ Path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{20D04FE0-3AEA-1069-A2D8-08002B30309D}\DefaultIcon"; Icon = "$iconsDir\system-thispc.ico,0" },
    @{ Path = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}\DefaultIcon"; Icon = "$iconsDir\system-network.ico,0" }
)

foreach ($entry in $hkcuClsids) {
    if (-not (Test-Path $entry.Path)) { New-Item -Path $entry.Path -Force | Out-Null }
    Set-ItemProperty -Path $entry.Path -Name "(default)" -Value $entry.Icon -Type String -Force
}

# Detección dinámica de cualquier CLSID de OneDrive sin hardcodear cuentas ni GUIDs de máquina
Get-ChildItem "HKCU:\Software\Classes\CLSID" -ErrorAction SilentlyContinue | ForEach-Object {
    $label = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).'(default)'
    if ($label -match '^OneDrive') {
        $odIconKey = Join-Path $_.PSPath "DefaultIcon"
        if (-not (Test-Path $odIconKey)) { New-Item -Path $odIconKey -Force | Out-Null }
        Set-ItemProperty -Path $odIconKey -Name "(default)" -Value "$iconsDir\system-onedrive.ico,0" -Type String -Force
    }
}
Write-Host "  -> Iconos de sistema (Escritorio, Documentos, Inicio, Galería, Este equipo, Red y OneDrive) aplicados." -ForegroundColor Green

# 3. desktop.ini para carpetas de usuario y trabajo (preservando LocalizedResourceName)
$docsPath = [Environment]::GetFolderPath("MyDocuments")
$desktopPath = [Environment]::GetFolderPath("Desktop")
$downloadsPath = (Get-ItemProperty "HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\User Shell Folders" -Name "{374DE290-123F-4565-9164-39C4925E467B}" -ErrorAction SilentlyContinue)."{374DE290-123F-4565-9164-39C4925E467B}"
if (-not $downloadsPath) { $downloadsPath = Join-Path $env:USERPROFILE "Downloads" }

$folderMap = @{
    $desktopPath                     = "$iconsDir\folder-desktop.ico,0"
    $downloadsPath                   = "$iconsDir\folder-downloads.ico,0"
    $docsPath                        = "$iconsDir\folder-documents.ico,0"
    (Join-Path $docsPath "Empresa")  = "$iconsDir\folder-empresa.ico,0"
    (Join-Path $docsPath "Proyectos")= "$iconsDir\folder-proyectos.ico,0"
    (Join-Path $docsPath "Cursos")   = "$iconsDir\folder-cursos.ico,0"
}

foreach ($folder in $folderMap.Keys) {
    if (-not $folder -or -not (Test-Path $folder)) { continue }
    $ini = Join-Path $folder "desktop.ini"
    $iconVal = $folderMap[$folder]
    if (Test-Path $ini) {
        & attrib.exe -h -s -r "$ini" 2>$null | Out-Null
        $lines = Get-Content -Path $ini -ErrorAction SilentlyContinue
        $out = @()
        $replaced = $false
        foreach ($line in $lines) {
            if ($line -match '^\s*IconResource\s*=') {
                $out += "IconResource=$iconVal"
                $replaced = $true
            } elseif ($line -match '^\s*IconFile\s*=' -or $line -match '^\s*IconIndex\s*=') {
                continue
            } else {
                $out += $line
            }
        }
        if (-not $replaced) {
            if (-not ($out -match '^\s*\[\.ShellClassInfo\]')) { $out = @("[.ShellClassInfo]") + $out }
            $out += "IconResource=$iconVal"
        }
        Set-Content -Path $ini -Value $out -Encoding Unicode
    } else {
        Set-Content -Path $ini -Value @("[.ShellClassInfo]", "IconResource=$iconVal") -Encoding Unicode
    }
    & attrib.exe +h +s "$ini" 2>$null | Out-Null
    & attrib.exe +r "$folder" 2>$null | Out-Null
}

# 4. Deshabilitar overlays visuales de Google Drive (generando respaldo reversible)
$overlayRoot = "HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\ShellIconOverlayIdentifiers"
$restoreLines = @("Windows Registry Editor Version 5.00", "")
try {
    Get-ChildItem -Path $overlayRoot -ErrorAction SilentlyContinue | Where-Object { $_.PSChildName -match 'GoogleDrive' } | ForEach-Object {
        $guid = (Get-ItemProperty $_.PSPath -ErrorAction SilentlyContinue).'(default)'
        $restoreLines += "[HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\ShellIconOverlayIdentifiers\$($_.PSChildName)]"
        $restoreLines += "@=`"$guid`""
        $restoreLines += ""
        Remove-Item -Path $_.PSPath -Recurse -Force -ErrorAction SilentlyContinue
    }
    if ($restoreLines.Count -gt 2) {
        Set-Content -Path (Join-Path $iconsDir "restore-gdrive-overlays.reg") -Value $restoreLines -Encoding ASCII
        Write-Host "  -> Overlays visuales de Google Drive desactivados (respaldo en restore-gdrive-overlays.reg)." -ForegroundColor Green
    }
} catch {
    Write-Warning "  -> No se pudieron ajustar los overlays de Google Drive: $_"
}

# 5. Generar archivo de desinstalación completo en un clic
$uninstallReg = @"
Windows Registry Editor Version 5.00

[HKEY_LOCAL_MACHINE\SOFTWARE\Microsoft\Windows\CurrentVersion\Explorer\Shell Icons]
"3"=-
"4"=-
"7"=-
"8"=-

[-HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}]
[-HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{d3162b92-9365-467a-956b-92703aca08af}]
[-HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{20D04FE0-3AEA-1069-A2D8-08002B30309D}]
[-HKEY_CURRENT_USER\Software\Microsoft\Windows\CurrentVersion\Explorer\CLSID\{F02C1A0D-BE21-4350-88B0-7367FC96EF3C}]
[-HKEY_CURRENT_USER\Software\Classes\CLSID\{B4BFCC3A-DB2C-424C-B029-7FE99A87C641}]
[-HKEY_CURRENT_USER\Software\Classes\CLSID\{d3162b92-9365-467a-956b-92703aca08af}]
[-HKEY_CURRENT_USER\Software\Classes\CLSID\{A8CDFF1C-4878-43be-B5FD-F8091C1C60D0}]
[-HKEY_CURRENT_USER\Software\Classes\CLSID\{f874310e-b6b7-47dc-bc84-b9e6b38f5903}]
[-HKEY_CURRENT_USER\Software\Classes\CLSID\{e88865ea-0e1c-4e20-9aa6-edcd0212c87c}]
"@
Set-Content -Path (Join-Path $iconsDir "uninstall-synthex-icons.reg") -Value $uninstallReg -Encoding ASCII

Write-Host "[SYNTHEX ICONS] Completado. Reinicia explorer.exe o cierra sesión para refrescar la caché de iconos." -ForegroundColor Green
