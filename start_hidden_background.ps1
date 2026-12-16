param(
    [string]$ProjectRoot = $PSScriptRoot,
    [string]$Mode = "background"
)

Set-Location -Path $ProjectRoot
$pythonw = @(
    (Join-Path $ProjectRoot ".venv\Scripts\pythonw.exe"),
    "C:\Users\lucaa\AppData\Local\Programs\Python\Python314\pythonw.exe",
    (Get-Command pythonw.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
) | Where-Object { $_ -and (Test-Path $_) } | Select-Object -First 1

if (-not $pythonw) {
    $pythonw = "pythonw.exe"
}

$serviceScript = Join-Path $ProjectRoot "resource_discovery\windows_service.py"
$serviceConfig = Join-Path $ProjectRoot "resource_discovery\service_config.json"

Start-Process `
    -FilePath $pythonw `
    -ArgumentList "`"$serviceScript`" --headless --config `"$serviceConfig`" --mode $Mode" `
    -WorkingDirectory $ProjectRoot `
    -WindowStyle Hidden `
    -Priority BelowNormal
