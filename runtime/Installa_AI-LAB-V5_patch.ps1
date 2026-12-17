# Posizionare questo script nella stessa cartella dei tre file forniti.
# Mostra destinazioni senza modificare file: .\Installa_AI-LAB-V5_patch.ps1
# Per applicare: .\Installa_AI-LAB-V5_patch.ps1 -Apply
param([switch]$Apply)
$ErrorActionPreference = 'Stop'
$root = 'D:\AI-LAB-V5'
if (-not (Test-Path (Join-Path $root '.venv\Scripts\python.exe'))) {
    throw 'Repository atteso non trovato: D:\AI-LAB-V5 o .venv mancante'
}
$items = @(
    @{ Source='AI-LAB-V5_app.py'; Target='server\app.py' },
    @{ Source='AI-LAB-V5_launcher.py'; Target='launcher.py' },
    @{ Source='AI-LAB-V5_master_loop.py'; Target='runtime\master_loop.py' }
)
foreach ($item in $items) {
    if (-not (Test-Path (Join-Path $PSScriptRoot $item.Source))) {
        throw "File sorgente mancante: $($item.Source)"
    }
    if (-not (Test-Path (Join-Path $root $item.Target))) {
        throw "File destinatario mancante: $($item.Target)"
    }
}
if (-not $Apply) {
    Write-Host 'Anteprima (nessuna modifica):' -ForegroundColor Cyan
    $items | ForEach-Object { Write-Host "$($_.Source) -> $root\$($_.Target)" }
    exit 0
}
$backup = Join-Path $root ('backup_runtime_patch_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
foreach ($item in $items) {
    $dest = Join-Path $root $item.Target
    $saved = Join-Path $backup $item.Target
    New-Item -ItemType Directory -Path (Split-Path $saved) -Force | Out-Null
    Copy-Item -LiteralPath $dest -Destination $saved -Force
}
$py = Join-Path $root '.venv\Scripts\python.exe'
try {
    foreach ($item in $items) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item.Source) -Destination (Join-Path $root $item.Target) -Force
    }
    & $py -m py_compile (Join-Path $root 'server\app.py') (Join-Path $root 'launcher.py') (Join-Path $root 'runtime\master_loop.py')
    if ($LASTEXITCODE -ne 0) { throw 'Compilazione Python non riuscita' }
    Write-Host "PATCH_OK. Backup: $backup" -ForegroundColor Green
}
catch {
    foreach ($item in $items) {
        Copy-Item -LiteralPath (Join-Path $backup $item.Target) -Destination (Join-Path $root $item.Target) -Force
    }
    throw "Installazione annullata; file ripristinati. Dettaglio: $_"
}
