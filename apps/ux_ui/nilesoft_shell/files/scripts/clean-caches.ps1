param(
    [Parameter(Mandatory=$true)]
    [string]$TargetDir
)

$TargetDir = $TargetDir.TrimEnd('\', '"')
if (-not (Test-Path -LiteralPath $TargetDir -PathType Container)) {
    Write-Host "Directorio no valido: $TargetDir" -ForegroundColor Red
    exit 1
}

$cacheNames = @(
    'node_modules', '.dart_tool', 'build', 'dist', '.next', '.nuxt',
    'target', '__pycache__', '.pytest_cache', '.angular', '.turbo', '.vite'
)

Write-Host "`nBuscando caches de proyecto en: $TargetDir`n" -ForegroundColor Cyan

$found = Get-ChildItem -LiteralPath $TargetDir -Directory -Force -ErrorAction SilentlyContinue |
    Where-Object { $cacheNames -contains $_.Name }

if (-not $found -or $found.Count -eq 0) {
    Write-Host "No se encontraron carpetas de cache en el nivel principal." -ForegroundColor Yellow
    exit 0
}

$totalBytes = 0
$items = foreach ($dir in $found) {
    $size = (Get-ChildItem -LiteralPath $dir.FullName -Recurse -File -Force -ErrorAction SilentlyContinue | Measure-Object -Property Length -Sum).Sum
    if (-not $size) { $size = 0 }
    $totalBytes += $size
    [PSCustomObject]@{
        Carpeta = $dir.Name
        TamanoMB = [math]::Round($size / 1MB, 2)
        Ruta = $dir.FullName
    }
}

$items | Format-Table Carpeta, TamanoMB, Ruta -AutoSize
$totalMB = [math]::Round($totalBytes / 1MB, 2)
Write-Host "Total a liberar: $totalMB MB" -ForegroundColor Cyan

$confirm = Read-Host "`n¿Eliminar estas $($items.Count) carpetas? [S/N]"
if ($confirm -notin @('S', 's', 'Y', 'y', 'SI', 'si')) {
    Write-Host "Operacion cancelada." -ForegroundColor Yellow
    exit 0
}

foreach ($item in $items) {
    Write-Host "Eliminando $($item.Carpeta)..." -ForegroundColor DarkGray
    Remove-Item -LiteralPath $item.Ruta -Recurse -Force -ErrorAction Continue
}

Write-Host "`nLimpieza completada." -ForegroundColor Green
