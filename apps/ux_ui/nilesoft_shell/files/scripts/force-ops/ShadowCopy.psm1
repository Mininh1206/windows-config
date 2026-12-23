# Volume Shadow Copy (VSS) resilient file and folder copy module.

if (-not (Get-Command Test-IsAdmin -ErrorAction SilentlyContinue)) {
    Import-Module (Join-Path $PSScriptRoot 'LockDetector.psm1')
}

function Copy-ViaShadowCopy {
    param(
        [Parameter(Mandatory = $true)][string]$SourcePath,
        [Parameter(Mandatory = $true)][string]$DestPath
    )

    if (-not (Test-IsAdmin)) {
        Write-Host "VSS requiere permisos de Administrador." -ForegroundColor Red
        return $false
    }

    $root = [System.IO.Path]::GetPathRoot($SourcePath)
    if ($root -notmatch '^[A-Za-z]:\\$') {
        Write-Host "VSS solo soporta unidades locales con letra (ej. C:\, A:\)." -ForegroundColor Yellow
        return $false
    }

    Write-Host "  Creando instantanea temporal VSS en $root..." -ForegroundColor Cyan
    $shadowId = $null
    try {
        $result = Invoke-CimMethod -ClassName Win32_ShadowCopy -MethodName Create -Arguments @{
            Volume  = $root
            Context = 'ClientAccessible'
        }
        if ($result.ReturnValue -ne 0 -or -not $result.ShadowID) {
            Write-Host "  No se pudo crear instantanea VSS (codigo $($result.ReturnValue))." -ForegroundColor Yellow
            return $false
        }

        $shadowId = $result.ShadowID
        $shadowObj = Get-CimInstance -ClassName Win32_ShadowCopy | Where-Object { $_.ID -eq $shadowId }
        $vssSource = "$($shadowObj.DeviceObject.TrimEnd('\'))\$($SourcePath.Substring($root.Length))"

        Write-Host "  Copiando desde instantanea VSS (sin cerrar procesos)..." -ForegroundColor Cyan
        if (Test-Path -LiteralPath $SourcePath -PathType Leaf) {
            [ForceOps.Win32Native]::CopyFileShared($vssSource, $DestPath)
            return $true
        }

        $null = New-Item -ItemType Directory -Path $DestPath -Force
        & robocopy "$vssSource" "$DestPath" /E /COPY:DAT /R:1 /W:1 /MT:8 /NP
        return ($LASTEXITCODE -lt 8)
    } catch {
        Write-Host "  Error en copia VSS: $($_.Exception.Message)" -ForegroundColor Yellow
        return $false
    } finally {
        if ($shadowId) {
            try {
                Get-CimInstance -ClassName Win32_ShadowCopy |
                    Where-Object { $_.ID -eq $shadowId } |
                    Remove-CimInstance -ErrorAction SilentlyContinue
                Write-Host "  Instantanea VSS temporal eliminada." -ForegroundColor DarkGray
            } catch { }
        }
    }
}

Export-ModuleMember -Function Copy-ViaShadowCopy
