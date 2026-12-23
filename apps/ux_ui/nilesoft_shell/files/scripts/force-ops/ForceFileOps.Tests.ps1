# Automated test suite for the ForceOps modular PowerShell toolkit.
# Run with: pwsh -NoProfile -File .\ForceFileOps.Tests.ps1
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$script:Passed = 0; $script:Failed = 0
$lockDetectorPath = Join-Path $PSScriptRoot 'LockDetector.psm1'

function Invoke-TestCase([string]$Name, [scriptblock]$Body) {
    try { & $Body; $script:Passed++; Write-Host "[PASS] $Name" -ForegroundColor Green }
    catch { $script:Failed++; Write-Host "[FAIL] $Name -> $($_.Exception.Message)" -ForegroundColor Red }
}

function Assert-True([bool]$Condition, [string]$Message) {
    if (-not $Condition) { throw "Assertion failed: $Message" }
}

function Start-FileLockerProcess([string]$FilePath, [string]$ShareMode = 'ReadWrite') {
    $readyFile = "$FilePath.ready"
    $cmd = "`$fs=[IO.File]::Open('$FilePath',[IO.FileMode]::Open,[IO.FileAccess]::ReadWrite,[IO.FileShare]::$ShareMode);[IO.File]::WriteAllText('$readyFile','1');Start-Sleep 30;`$fs.Dispose()"
    $proc = Start-Process -FilePath 'pwsh' -ArgumentList '-NoProfile', '-Command', $cmd -PassThru -WindowStyle Hidden
    $deadline = (Get-Date).AddSeconds(8)
    while (-not (Test-Path -LiteralPath $readyFile) -and (Get-Date) -lt $deadline) { Start-Sleep -Milliseconds 100 }
    if (-not (Test-Path -LiteralPath $readyFile)) {
        Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        throw "Locker subprocess did not acquire lock within timeout."
    }
    return $proc
}

Invoke-TestCase 'Win32Native.cs compiles cleanly and exposes required API' {
    Import-Module $lockDetectorPath -Force
    $native = 'ForceOps.Win32Native' -as [type]
    Assert-True ($null -ne $native -and $null -ne ('ForceOps.LockingProcessInfo' -as [type])) 'ForceOps types must be loaded'
    foreach ($method in @('GetLockingProcessesRM', 'ScheduleDeleteOnReboot', 'CopyFileShared')) {
        Assert-True ($null -ne $native.GetMethod($method)) "Missing method $method"
    }
}

Invoke-TestCase 'Get-LockingProcesses detects subprocess holding a file lock' {
    $tempFile = Join-Path ([IO.Path]::GetTempPath()) "forceops_lock_$([guid]::NewGuid().ToString('N')).txt"
    [IO.File]::WriteAllText($tempFile, 'locked-content')
    $locker = $null
    try {
        $locker = Start-FileLockerProcess $tempFile 'None'
        $locks = @(Get-LockingProcesses -TargetPaths @($tempFile))
        Assert-True (@($locks | Where-Object { $_.Pid -eq $locker.Id }).Count -ge 1) "Expected PID $($locker.Id) in lock list"
    } finally {
        if ($locker -and -not $locker.HasExited) { Stop-Process -Id $locker.Id -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Milliseconds 200
        Remove-Item -LiteralPath $tempFile, "$tempFile.ready" -Force -ErrorAction SilentlyContinue
    }
}

Invoke-TestCase 'CopyFileShared copies a file opened by another process' {
    $tempDir = Join-Path ([IO.Path]::GetTempPath()) "forceops_copy_$([guid]::NewGuid().ToString('N'))"
    $null = New-Item -ItemType Directory -Path $tempDir -Force
    $srcFile = Join-Path $tempDir 'source.txt'; $dstFile = Join-Path $tempDir 'nested\copied.txt'
    $expected = 'shared-copy-payload-2026'
    [IO.File]::WriteAllText($srcFile, $expected)
    $locker = $null
    try {
        $locker = Start-FileLockerProcess $srcFile 'ReadWrite'
        [ForceOps.Win32Native]::CopyFileShared($srcFile, $dstFile)
        Assert-True (Test-Path -LiteralPath $dstFile) 'Destination file was not created'
        Assert-True (([IO.File]::ReadAllText($dstFile)) -eq $expected) 'Copied file content mismatch'
    } finally {
        if ($locker -and -not $locker.HasExited) { Stop-Process -Id $locker.Id -Force -ErrorAction SilentlyContinue }
        Start-Sleep -Milliseconds 200
        Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue
    }
}

Invoke-TestCase 'Test-IsCriticalProcess protects Windows system processes' {
    foreach ($name in @('System', 'lsass', 'csrss', 'svchost', 'dwm', 'WININIT')) {
        Assert-True (Test-IsCriticalProcess $name) "Expected '$name' to be critical"
    }
    foreach ($name in @('notepad', 'explorer', 'pwsh', 'code')) {
        Assert-True (-not (Test-IsCriticalProcess $name)) "Expected '$name' to be non-critical"
    }
}

Invoke-TestCase 'Resolve-TargetPaths parses pipe-separated paths and skips missing ones' {
    $tempDir = Join-Path ([IO.Path]::GetTempPath()) "forceops_paths_$([guid]::NewGuid().ToString('N'))"
    $null = New-Item -ItemType Directory -Path $tempDir -Force
    $fileA = Join-Path $tempDir 'alpha.txt'; $fileB = Join-Path $tempDir 'beta.txt'
    [IO.File]::WriteAllText($fileA, 'a'); [IO.File]::WriteAllText($fileB, 'b')
    try {
        $resolved = @(Resolve-TargetPaths -RawPaths " `"$fileA`" | $fileB\ | C:\NonExistent_ForceOps_99999 |   ")
        Assert-True ($resolved.Count -eq 2 -and $resolved[0] -eq $fileA -and $resolved[1] -eq $fileB) 'Unexpected resolved paths'
    } finally { Remove-Item -LiteralPath $tempDir -Recurse -Force -ErrorAction SilentlyContinue }
}

Write-Host "`nResumen de pruebas: $($script:Passed) pasadas, $($script:Failed) fallidas." -ForegroundColor Cyan
if ($script:Failed -gt 0) { exit 1 }
