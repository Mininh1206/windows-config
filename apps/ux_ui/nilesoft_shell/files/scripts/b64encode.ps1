param([string]$FilePath)
$b = [Convert]::ToBase64String([IO.File]::ReadAllBytes($FilePath))
$b | Set-Clipboard
Write-Host "Base64 copiado al portapapeles ($($b.Length) caracteres)" -ForegroundColor Green
