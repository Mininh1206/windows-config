# Forced filesystem actions module (Copy, Move, Delete, Rename, Ownership, Reboot, Inspect, Unlock).
if (-not (Get-Command Get-LockingProcesses -ErrorAction SilentlyContinue)) { Import-Module (Join-Path $PSScriptRoot 'LockDetector.psm1') }
if (-not (Get-Command Copy-ViaShadowCopy -ErrorAction SilentlyContinue)) { Import-Module (Join-Path $PSScriptRoot 'ShadowCopy.psm1') }

function Write-SectionHeader([string]$Title) { Write-Host "`n================================================================`n  $Title`n================================================================" -ForegroundColor Cyan }

function Select-DestinationFolder([string]$Description) {
    Add-Type -AssemblyName System.Windows.Forms
    $dialog = New-Object System.Windows.Forms.FolderBrowserDialog
    $dialog.Description = $Description; $dialog.ShowNewFolderButton = $true; $dialog.UseDescriptionForTitle = $true
    if ($dialog.ShowDialog() -eq [System.Windows.Forms.DialogResult]::OK) { return $dialog.SelectedPath.TrimEnd('\') }
    return $null
}

function Clear-FileAttributes([string]$Path, [bool]$IsDirectory) { if ($IsDirectory) { & attrib -R -H -S "$Path" /S /D 2>$null } else { & attrib -R -H -S "$Path" 2>$null } }

function Copy-ItemResilient([string]$Source, [string]$Destination) {
    if (Test-Path -LiteralPath $Source -PathType Leaf) {
        try { [ForceOps.Win32Native]::CopyFileShared($Source, $Destination); return $true } catch { }
        return (Copy-ViaShadowCopy -SourcePath $Source -DestPath $Destination)
    }
    $null = New-Item -ItemType Directory -Path $Destination -Force
    $roboArgs = @("$Source", "$Destination", '/E', '/COPY:DAT', '/R:1', '/W:1', '/MT:8', '/NP')
    if (Test-IsAdmin) { $roboArgs += '/B' }
    & robocopy @roboArgs
    if ($LASTEXITCODE -lt 8) { return $true }
    return (Copy-ViaShadowCopy -SourcePath $Source -DestPath $Destination)
}

function Release-LocksIfPresent([string[]]$TargetPaths, [switch]$NonInteractive) {
    $locks = @(Get-LockingProcesses -TargetPaths $TargetPaths)
    if ($locks.Count -eq 0) { return $true }
    Show-LockingProcesses -Locks $locks
    return (Stop-LockingProcesses -Locks $locks -NonInteractive:$NonInteractive)
}

function Request-DeleteOnReboot([string]$Path, [string]$PromptMessage, [switch]$NonInteractive) {
    if ($NonInteractive -or (Read-Host $PromptMessage) -notmatch '^[sSyY]') { return }
    if ([ForceOps.Win32Native]::ScheduleDeleteOnReboot($Path)) { Write-Host "  [OK] Programado para eliminarse al reiniciar." -ForegroundColor Green }
    else { Write-Host "  [ERROR] No se pudo programar la eliminacion al reiniciar." -ForegroundColor Red }
}

function Invoke-TakeOwnership([string[]]$TargetPaths) {
    Write-SectionHeader 'TOMAR PROPIEDAD Y PERMISOS TOTALES'
    $user = "$env:USERDOMAIN\$env:USERNAME"
    foreach ($tp in $TargetPaths) {
        Write-Host "`nProcesando: $tp" -ForegroundColor Cyan
        $isDir = Test-Path -LiteralPath $tp -PathType Container
        if ($isDir) { & takeown /f "$tp" /r /d y | Out-Null; & icacls "$tp" /grant "*S-1-5-32-544:(OI)(CI)F" "${user}:(OI)(CI)F" /t /c /l /q | Out-Null }
        else { & takeown /f "$tp" | Out-Null; & icacls "$tp" /grant "*S-1-5-32-544:F" "${user}:F" /c /l /q | Out-Null }
        Clear-FileAttributes $tp $isDir
        Write-Host "  [OK] Propiedad y control total asignados." -ForegroundColor Green
    }
}

function Invoke-ForcedCopy([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'COPIADO FORZADO (ANTI-BLOQUEO)'
    $destParent = Select-DestinationFolder 'Selecciona la carpeta DESTINO para el copiado forzado'
    if (-not $destParent) { Write-Host "Operacion cancelada." -ForegroundColor Yellow; return }
    foreach ($tp in $TargetPaths) {
        $leaf = Split-Path -Path $tp -Leaf
        $destPath = Join-Path $destParent $leaf
        if ($destPath -eq $tp) { $destPath = Join-Path $destParent "$([System.IO.Path]::GetFileNameWithoutExtension($leaf))_copia$([System.IO.Path]::GetExtension($leaf))" }
        Write-Host "`nOrigen:  $tp`nDestino: $destPath" -ForegroundColor White
        if (Copy-ItemResilient $tp $destPath) { Write-Host "  [OK] Copiado correctamente (sin cerrar procesos)." -ForegroundColor Green; continue }
        Write-Host "  [Nivel 3] Buscando procesos bloqueantes..." -ForegroundColor Yellow
        if ((Release-LocksIfPresent @($tp) -NonInteractive:$NonInteractive) -and (Copy-ItemResilient $tp $destPath)) { Write-Host "  [OK] Copiado tras liberar procesos." -ForegroundColor Green }
        else { Write-Host "  [ERROR] No se pudo copiar '$tp'." -ForegroundColor Red }
    }
}

function Invoke-ForcedMove([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'CORTADO / MOVIMIENTO FORZADO'
    $destParent = Select-DestinationFolder 'Selecciona la carpeta DESTINO donde mover los elementos'
    if (-not $destParent) { Write-Host "Operacion cancelada." -ForegroundColor Yellow; return }
    $null = Release-LocksIfPresent $TargetPaths -NonInteractive:$NonInteractive
    foreach ($tp in $TargetPaths) {
        $destPath = Join-Path $destParent (Split-Path -Path $tp -Leaf)
        if ($destPath -eq $tp) { Write-Host "[Omitido] Origen y destino son iguales: $tp" -ForegroundColor Yellow; continue }
        if ($destPath.StartsWith("$tp\", [System.StringComparison]::OrdinalIgnoreCase)) { Write-Host "[Error] No puedes mover una carpeta dentro de si misma: $tp" -ForegroundColor Red; continue }
        Write-Host "`nMoviendo: $tp -> $destPath" -ForegroundColor Cyan
        try { Move-Item -LiteralPath $tp -Destination $destPath -Force -ErrorAction Stop; Write-Host "  [OK] Movido correctamente." -ForegroundColor Green }
        catch {
            Write-Host "  Movimiento directo fallo. Copiando y forzando borrado..." -ForegroundColor Yellow
            if (-not (Copy-ItemResilient $tp $destPath)) { Write-Host "  [ERROR] No se pudo copiar ni mover '$tp'." -ForegroundColor Red; continue }
            Clear-FileAttributes $tp (Test-Path -LiteralPath $tp -PathType Container)
            try { Remove-Item -LiteralPath $tp -Recurse -Force -ErrorAction Stop; Write-Host "  [OK] Movido (copia y eliminacion forzada)." -ForegroundColor Green }
            catch {
                Write-Host "  [Aviso] Copiado al destino, pero el origen sigue bloqueado por el sistema." -ForegroundColor Yellow
                Request-DeleteOnReboot $tp '  Programar eliminacion del origen al reiniciar Windows? [S/N]' -NonInteractive:$NonInteractive
            }
        }
    }
}

function Invoke-ForcedDelete([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'ELIMINACION FORZADA (PERMANENTE)'
    Write-Host "Elementos a eliminar PERMANENTEMENTE (sin Papelera):" -ForegroundColor Red
    foreach ($tp in $TargetPaths) { Write-Host "  - $tp" -ForegroundColor White }
    if (-not $NonInteractive -and (Read-Host "`nEscribe 'ELIMINAR' para confirmar") -ne 'ELIMINAR') { Write-Host "Eliminacion cancelada." -ForegroundColor Yellow; return }
    $null = Release-LocksIfPresent $TargetPaths -NonInteractive:$NonInteractive
    foreach ($tp in $TargetPaths) {
        Write-Host "`nEliminando: $tp" -ForegroundColor Cyan
        Clear-FileAttributes $tp (Test-Path -LiteralPath $tp -PathType Container)
        try { Remove-Item -LiteralPath $tp -Recurse -Force -ErrorAction Stop; Write-Host "  [OK] Eliminado correctamente." -ForegroundColor Green; continue } catch { }
        Invoke-TakeOwnership @($tp)
        try { Remove-Item -LiteralPath $tp -Recurse -Force -ErrorAction Stop; Write-Host "  [OK] Eliminado tras tomar propiedad." -ForegroundColor Green }
        catch {
            Write-Host "  [Aviso] Sigue bloqueado: $($_.Exception.Message)" -ForegroundColor Red
            Request-DeleteOnReboot $tp '  Programar eliminacion automatica al reiniciar Windows? [S/N]' -NonInteractive:$NonInteractive
        }
    }
}

function Invoke-ForcedRename([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'RENOMBRADO FORZADO'
    $tp = $TargetPaths[0]; $currentName = Split-Path -Path $tp -Leaf
    Write-Host "Ruta actual: $tp" -ForegroundColor White
    $newName = Read-Host "Nuevo nombre (actual: $currentName)"
    if ([string]::IsNullOrWhiteSpace($newName) -or $newName -eq $currentName) { Write-Host "Renombrado cancelado." -ForegroundColor Yellow; return }
    $null = Release-LocksIfPresent @($tp) -NonInteractive:$NonInteractive
    try { Rename-Item -LiteralPath $tp -NewName $newName -Force -ErrorAction Stop; Write-Host "[OK] Renombrado a '$newName'." -ForegroundColor Green }
    catch { Write-Host "[ERROR] No se pudo renombrar: $($_.Exception.Message)" -ForegroundColor Red }
}

function Invoke-InspectLocks([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'INSPECTOR DE PROCESOS BLOQUEANTES'
    foreach ($tp in $TargetPaths) { Write-Host "Objetivo: $tp" -ForegroundColor White }
    while ($true) {
        $locks = @(Get-LockingProcesses -TargetPaths $TargetPaths)
        Show-LockingProcesses -Locks $locks
        if ($NonInteractive -or $locks.Count -eq 0) { break }
        Write-Host "`nOpciones: [K] Cerrar todos los no criticos | [P] Elegir PIDs | [R] Re-escanear | [Enter] Salir" -ForegroundColor Cyan
        $opt = (Read-Host 'Accion').ToUpper()
        if ($opt -eq 'K') { $null = Stop-LockingProcesses -Locks $locks -ForceAllNonCritical }
        elseif ($opt -eq 'P') {
            $pids = (Read-Host 'Introduce los PIDs separados por coma (ej. 1234,5678)') -split ',' | ForEach-Object { $_.Trim() } | Where-Object { $_ -match '^\d+$' } | ForEach-Object { [int]$_ }
            $subset = @($locks | Where-Object { $pids -contains $_.Pid })
            if ($subset.Count -gt 0) { $null = Stop-LockingProcesses -Locks $subset -ForceAllNonCritical } else { Write-Host "Ningun PID coincide con la lista." -ForegroundColor Yellow }
        } elseif ($opt -ne 'R') { break }
    }
}

function Invoke-UnlockTarget([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'DESBLOQUEAR ARCHIVO / CARPETA (CERRAR PROCESOS)'
    foreach ($tp in $TargetPaths) { Write-Host "Objetivo: $tp" -ForegroundColor White }
    $locks = @(Get-LockingProcesses -TargetPaths $TargetPaths)
    Show-LockingProcesses -Locks $locks
    if ($locks.Count -gt 0) {
        $null = Stop-LockingProcesses -Locks $locks -NonInteractive:$NonInteractive
        $remaining = @(Get-LockingProcesses -TargetPaths $TargetPaths)
        if ($remaining.Count -eq 0) { Write-Host "`n[OK] Recurso completamente liberado." -ForegroundColor Green }
        else { Write-Host "`n[Aviso] Aun quedan $($remaining.Count) proceso(s) activos." -ForegroundColor Yellow; Show-LockingProcesses -Locks $remaining }
    }
}

function Invoke-DeleteOnReboot([string[]]$TargetPaths, [switch]$NonInteractive) {
    Write-SectionHeader 'PROGRAMAR ELIMINACION AL REINICIAR'
    foreach ($tp in $TargetPaths) { Write-Host "  - $tp" -ForegroundColor White }
    if (-not $NonInteractive -and (Read-Host "`nProgramar estos elementos para eliminarse en el proximo arranque de Windows? [S/N]") -notmatch '^[sSyY]') {
        Write-Host "Operacion cancelada." -ForegroundColor Yellow; return
    }
    foreach ($tp in $TargetPaths) {
        if ([ForceOps.Win32Native]::ScheduleDeleteOnReboot($tp)) { Write-Host "[OK] Programado: $tp" -ForegroundColor Green }
        else { Write-Host "[ERROR] Fallo al programar: $tp (tienes permisos de Administrador?)" -ForegroundColor Red }
    }
}

Export-ModuleMember -Function Invoke-ForcedCopy, Invoke-ForcedMove, Invoke-ForcedDelete, Invoke-ForcedRename, Invoke-TakeOwnership, Invoke-DeleteOnReboot, Invoke-InspectLocks, Invoke-UnlockTarget
