# Avvia il Control Center come servizio residente (Windows, PowerShell).
# Uso:  .\run_control_center.ps1 [-Port 8765] [-OllamaUrl http://127.0.0.1:11434] [-Token SEGRETO]
param(
    [int]$Port = 8765,
    [string]$OllamaUrl = "http://127.0.0.1:11434",
    [string]$Token = $env:CONTROL_CENTER_TOKEN
)
Set-Location -Path $PSScriptRoot
$python = if (Test-Path ".\.venv\Scripts\python.exe") { ".\.venv\Scripts\python.exe" } else { "python" }
$argsList = @("-m", "src.control_center", "--port", $Port, "--ollama-url", $OllamaUrl)
if ($Token) { $argsList += @("--token", $Token) }
& $python @argsList
