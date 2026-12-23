# Multi-layer file lock detection and safe process termination module.

if (-not ('ForceOps.Win32Native' -as [type])) { Add-Type -Path (Join-Path $PSScriptRoot 'Win32Native.cs') }

$script:CriticalProcesses = @('System', 'Idle', 'Registry', 'smss', 'csrss', 'wininit', 'winlogon', 'services', 'lsass', 'lsaiso', 'svchost', 'fontdrvhost', 'dwm', 'Memory Compression')
$script:MaxScanFiles = 2000; $script:ExplorerRestartDelayMs = 600

function Test-IsCriticalProcess([string]$ProcessName) { return ($script:CriticalProcesses -contains $ProcessName) }

function Test-IsAdmin {
    $principal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
    return $principal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)
}

function Resolve-TargetPaths([string]$RawPaths) {
    $list = New-Object System.Collections.Generic.List[string]
    foreach ($entry in ($RawPaths -split '\|')) {
        $clean = $entry.Trim().Trim('"').TrimEnd('\')
        if ([string]::IsNullOrWhiteSpace($clean)) { continue }
        if ($clean -match '^[A-Za-z]:$') { $clean = "$clean\" }
        if (Test-Path -LiteralPath $clean) { $list.Add((Get-Item -LiteralPath $clean -Force).FullName) }
        else { Write-Host "[Aviso] Ruta no encontrada: $clean" -ForegroundColor Yellow }
    }
    return $list.ToArray()
}

function New-LockRecord([int]$ProcessId, [string]$ProcessName, [string]$Source, [double]$MemoryMB, [string]$ExecutablePath) {
    return [PSCustomObject]@{ Pid = $ProcessId; ProcessName = $ProcessName; Source = $Source; MemoryMB = $MemoryMB; IsCritical = (Test-IsCriticalProcess $ProcessName); ExecutablePath = $ExecutablePath }
}

function Test-PathMatch([string]$Candidate, [string[]]$NormalizedTargets) {
    if ([string]::IsNullOrEmpty($Candidate)) { return $false }
    foreach ($target in $NormalizedTargets) {
        if ($Candidate.Equals($target, [System.StringComparison]::OrdinalIgnoreCase) -or
            $Candidate.StartsWith("$target\", [System.StringComparison]::OrdinalIgnoreCase)) { return $true }
    }
    return $false
}

function Get-FilesForRestartManager([string[]]$TargetPaths) {
    $files = New-Object System.Collections.Generic.List[string]
    foreach ($tp in $TargetPaths) {
        if (Test-Path -LiteralPath $tp -PathType Leaf) { $files.Add($tp); continue }
        if (-not (Test-Path -LiteralPath $tp -PathType Container)) { continue }
        Write-Host "Escaneando archivos en '$tp'..." -ForegroundColor DarkGray
        try {
            $count = 0
            foreach ($f in [System.IO.Directory]::EnumerateFiles($tp, '*', [System.IO.SearchOption]::AllDirectories)) {
                $files.Add($f)
                if (++$count -ge $script:MaxScanFiles) {
                    Write-Host "  (Limite de $($script:MaxScanFiles) archivos alcanzado para escaneo rapido)" -ForegroundColor DarkYellow
                    break
                }
            }
        } catch {
            Get-ChildItem -LiteralPath $tp -File -Recurse -Force -ErrorAction SilentlyContinue |
                Select-Object -First $script:MaxScanFiles | ForEach-Object { $files.Add($_.FullName) }
        }
    }
    return $files.ToArray()
}

function Get-LockingProcesses([string[]]$TargetPaths) {
    $found = @{}
    $targets = @($TargetPaths | ForEach-Object { $_.TrimEnd('\') })
    $filesToCheck = Get-FilesForRestartManager $TargetPaths

    # Layer 1: Windows Restart Manager (rstrtmgr.dll)
    if ($filesToCheck.Count -gt 0) {
        foreach ($item in [ForceOps.Win32Native]::GetLockingProcessesRM($filesToCheck)) {
            if ($item.Pid -ne $PID) { $found[$item.Pid] = New-LockRecord $item.Pid $item.Name $item.Source $item.MemoryMB $item.ExecutablePath }
        }
    }

    # Layer 2: Loaded executables and DLL modules from target paths
    foreach ($proc in (Get-Process -ErrorAction SilentlyContinue)) {
        if ($proc.Id -eq $PID -or $found.ContainsKey($proc.Id)) { continue }
        try {
            $execPath = $proc.MainModule.FileName
            $candidates = @($execPath) + @($proc.Modules | ForEach-Object { $_.FileName })
            if ($candidates | Where-Object { Test-PathMatch $_ $targets } | Select-Object -First 1) {
                $found[$proc.Id] = New-LockRecord $proc.Id $proc.ProcessName 'LoadedModule' ([Math]::Round($proc.WorkingSet64 / 1MB, 1)) $execPath
            }
        } catch { }
    }

    # Layer 3: Process command lines via CIM
    try {
        foreach ($cp in (Get-CimInstance -ClassName Win32_Process -ErrorAction SilentlyContinue)) {
            $cpid = [int]$cp.ProcessId
            if ($cpid -eq $PID -or $found.ContainsKey($cpid) -or [string]::IsNullOrWhiteSpace($cp.CommandLine)) { continue }
            foreach ($nt in $targets) {
                if ($cp.CommandLine.IndexOf($nt, [System.StringComparison]::OrdinalIgnoreCase) -ge 0) {
                    $name = [System.IO.Path]::GetFileNameWithoutExtension($cp.Name)
                    $found[$cpid] = New-LockRecord $cpid $name 'CommandLine' ([Math]::Round($cp.WorkingSetSize / 1MB, 1)) $cp.ExecutablePath
                    break
                }
            }
        }
    } catch { }

    # Layer 4: Sysinternals handle64.exe / handle.exe when available in PATH
    $handleCmd = Get-Command handle64.exe, handle.exe -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($handleCmd) {
        foreach ($nt in $targets) {
            try {
                foreach ($line in (& $handleCmd.Source -accepteula -nobanner $nt 2>$null)) {
                    if ($line -match '^(\S+)\s+pid:\s*(\d+)\s+type:\s*(\S+)\s+') {
                        $hPid = [int]$Matches[2]
                        if ($hPid -eq $PID -or $found.ContainsKey($hPid)) { continue }
                        $found[$hPid] = New-LockRecord $hPid ([System.IO.Path]::GetFileNameWithoutExtension($Matches[1])) "Handle($($Matches[3]))" 0 ''
                    }
                }
            } catch { }
        }
    }
    return @($found.Values | Sort-Object IsCritical, ProcessName, Pid)
}

function Show-LockingProcesses([object[]]$Locks) {
    if (-not $Locks -or $Locks.Count -eq 0) { Write-Host "`nNo se detectaron procesos bloqueando la ruta seleccionada." -ForegroundColor Green; return }
    Write-Host "`nProcesos detectados usando el recurso ($($Locks.Count)):" -ForegroundColor Yellow
    $Locks | Format-Table -Property Pid, ProcessName, Source, MemoryMB, IsCritical, ExecutablePath -AutoSize | Out-Host
}

function Stop-LockingProcesses {
    param([object[]]$Locks, [switch]$ForceAllNonCritical, [switch]$NonInteractive)
    if (-not $Locks -or $Locks.Count -eq 0) { return $true }
    $nonCritical = @($Locks | Where-Object { -not $_.IsCritical })
    $critical = @($Locks | Where-Object { $_.IsCritical })
    if ($critical.Count -gt 0) { Write-Host "[Proteccion] Se omitiran procesos criticos de Windows: $($critical.ProcessName -join ', ')" -ForegroundColor Red }
    if ($nonCritical.Count -eq 0) { Write-Host "No hay procesos no criticos para cerrar." -ForegroundColor Yellow; return $false }
    if (($nonCritical | Where-Object { $_.ProcessName -ieq 'explorer' }) -and -not $NonInteractive) { Write-Host "[Aviso] explorer.exe esta bloqueando el recurso. Si se cierra, se reiniciara automaticamente." -ForegroundColor Yellow }
    if (-not $ForceAllNonCritical -and -not $NonInteractive) {
        if ((Read-Host "Cerrar estos $($nonCritical.Count) proceso(s) ahora? [S/N]") -notmatch '^[sSyY]') { Write-Host "Cierre cancelado por el usuario." -ForegroundColor Yellow; return $false }
    }
    $restartExplorer = $false
    foreach ($p in $nonCritical) {
        try {
            if ($p.ProcessName -ieq 'explorer') { $restartExplorer = $true }
            Write-Host "Cerrando $($p.ProcessName) (PID $($p.Pid))..." -ForegroundColor DarkYellow
            Stop-Process -Id $p.Pid -Force -ErrorAction Stop
        } catch { Write-Host "  No se pudo cerrar PID $($p.Pid): $($_.Exception.Message)" -ForegroundColor Red }
    }
    Start-Sleep -Milliseconds $script:ExplorerRestartDelayMs
    if ($restartExplorer -and -not (Get-Process -Name explorer -ErrorAction SilentlyContinue)) { Write-Host "Reiniciando Windows Explorer..." -ForegroundColor Cyan; Start-Process explorer.exe }
    return $true
}

Export-ModuleMember -Function Test-IsCriticalProcess, Test-IsAdmin, Resolve-TargetPaths, Get-LockingProcesses, Show-LockingProcesses, Stop-LockingProcesses
