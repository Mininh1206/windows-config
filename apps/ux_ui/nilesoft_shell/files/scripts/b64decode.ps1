param([string]$FilePath)
$t = Get-Content $FilePath -Raw
[IO.File]::WriteAllBytes("$FilePath.decoded", [Convert]::FromBase64String($t.Trim()))
Write-Host "Decodificado en $FilePath.decoded" -ForegroundColor Green
