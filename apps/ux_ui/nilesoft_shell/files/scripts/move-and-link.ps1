param(
    [Parameter(Mandatory=$true)]
    [string]$SourcePath
)

$SourcePath = $SourcePath.TrimEnd('\', '"')

if (-not (Test-Path -LiteralPath $SourcePath -PathType Container)) {
    Write-Host "Error: '$SourcePath' no es una carpeta valida." -ForegroundColor Red
    exit 1
}

# Evitar operar sobre raices de unidad (ej. C:\)
if ([System.IO.Path]::GetPathRoot($SourcePath).TrimEnd('\') -eq $SourcePath) {
    Write-Host "Error: No se puede mover la raiz de una unidad ($SourcePath)." -ForegroundColor Red
    exit 1
}

$sourceItem = Get-Item -LiteralPath $SourcePath -Force
if ($sourceItem.Attributes -band [System.IO.FileAttributes]::ReparsePoint) {
    Write-Host "Error: '$SourcePath' ya es un enlace simbolico o Junction." -ForegroundColor Yellow
    exit 1
}

Add-Type -AssemblyName System.Windows.Forms
$dialog = New-Object System.Windows.Forms.FolderBrowserDialog
$dialog.Description = "Selecciona la carpeta DESTINO donde se movera '$($sourceItem.Name)' (se creara la subcarpeta alli)"
$dialog.ShowNewFolderButton = $true
$dialog.UseDescriptionForTitle = $true

if ($dialog.ShowDialog() -ne [System.Windows.Forms.DialogResult]::OK) {
    Write-Host "Operacion cancelada por el usuario." -ForegroundColor Yellow
    exit 0
}

$destParent = $dialog.SelectedPath.TrimEnd('\')
$destPath = Join-Path $destParent $sourceItem.Name

if ($destPath -eq $SourcePath) {
    Write-Host "Error: El destino es igual al origen." -ForegroundColor Red
    exit 1
}
if ($destPath.StartsWith("$SourcePath\", [System.StringComparison]::OrdinalIgnoreCase)) {
    Write-Host "Error: El destino no puede estar dentro de la carpeta origen." -ForegroundColor Red
    exit 1
}
if (Test-Path -LiteralPath $destPath) {
    Write-Host "Error: Ya existe '$destPath' en el destino. Elige otro destino o renombralo antes." -ForegroundColor Red
    exit 1
}

Write-Host "`n================ RESUMEN DE MOVER CON LINKADO ================" -ForegroundColor Cyan
Write-Host "Origen (quedara como Junction): $SourcePath"
Write-Host "Destino real de los datos:      $destPath"
Write-Host "==============================================================`n" -ForegroundColor Cyan

$confirm = Read-Host "Escribe 'MOVER' para continuar"
if ($confirm -ne 'MOVER') {
    Write-Host "Operacion cancelada." -ForegroundColor Yellow
    exit 0
}

Write-Host "`n[1/3] Copiando datos con robocopy..." -ForegroundColor Cyan
$null = New-Item -ItemType Directory -Path $destPath -Force
& robocopy "$SourcePath" "$destPath" /E /COPYALL /DCOPY:DAT /XJ /R:2 /W:3 /MT:8 /NP
$rc = $LASTEXITCODE
if ($rc -ge 8) {
    Write-Host "Error en robocopy (codigo $rc). No se ha modificado el origen." -ForegroundColor Red
    exit $rc
}

$backupPath = "$SourcePath.__bak_link_$(Get-Random)"
Write-Host "`n[2/3] Creando Junction en origen..." -ForegroundColor Cyan
try {
    Rename-Item -LiteralPath $SourcePath -NewName (Split-Path $backupPath -Leaf) -Force -ErrorAction Stop
    New-Item -ItemType Junction -Path $SourcePath -Target $destPath -ErrorAction Stop | Out-Null
} catch {
    Write-Host "Error al crear Junction: $_" -ForegroundColor Red
    if ((Test-Path -LiteralPath $backupPath) -and -not (Test-Path -LiteralPath $SourcePath)) {
        Rename-Item -LiteralPath $backupPath -NewName $sourceItem.Name -Force
        Write-Host "Origen restaurado tras el fallo." -ForegroundColor Yellow
    }
    exit 1
}

Write-Host "`n[3/3] Eliminando copia temporal de origen..." -ForegroundColor Cyan
Remove-Item -LiteralPath $backupPath -Recurse -Force -ErrorAction Continue
if (Test-Path -LiteralPath $backupPath) {
    Write-Host "Aviso: Algunos archivos en '$backupPath' estaban bloqueados. Borralos manualmente tras reiniciar." -ForegroundColor Yellow
}

Write-Host "`nCompletado: '$SourcePath' -> '$destPath' (Junction activo)." -ForegroundColor Green
