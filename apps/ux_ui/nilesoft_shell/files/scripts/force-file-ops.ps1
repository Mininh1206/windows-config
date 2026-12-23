<#
.SYNOPSIS
    Lightweight CLI entrypoint for Nilesoft Shell forced file operations.
.DESCRIPTION
    Validates parameters, imports modular ForceOps components from force-ops/,
    and dispatches the requested filesystem action.
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet('Copy', 'Move', 'Delete', 'Rename', 'Inspect', 'Unlock', 'DeleteOnReboot', 'TakeOwnership')]
    [string]$Action,

    [Parameter(Mandatory = $true)]
    [string]$Paths,

    [switch]$NonInteractive
)

$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [System.Text.Encoding]::UTF8

$modulesDir = Join-Path $PSScriptRoot 'force-ops'
Import-Module (Join-Path $modulesDir 'LockDetector.psm1') -Force
Import-Module (Join-Path $modulesDir 'ShadowCopy.psm1') -Force
Import-Module (Join-Path $modulesDir 'FileActions.psm1') -Force

$resolvedPaths = @(Resolve-TargetPaths -RawPaths $Paths)
if ($resolvedPaths.Count -eq 0) {
    Write-Host "Error: No se proporciono ninguna ruta valida." -ForegroundColor Red
    exit 1
}

switch ($Action) {
    'Copy'           { Invoke-ForcedCopy -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'Move'           { Invoke-ForcedMove -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'Delete'         { Invoke-ForcedDelete -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'Rename'         { Invoke-ForcedRename -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'Inspect'        { Invoke-InspectLocks -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'Unlock'         { Invoke-UnlockTarget -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'DeleteOnReboot' { Invoke-DeleteOnReboot -TargetPaths $resolvedPaths -NonInteractive:$NonInteractive }
    'TakeOwnership'  { Invoke-TakeOwnership -TargetPaths $resolvedPaths }
}
