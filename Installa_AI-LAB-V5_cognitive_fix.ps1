# Posizionare questo script nella stessa cartella dei due file forniti.
# Anteprima (nessuna modifica):  .\Installa_AI-LAB-V5_cognitive_fix.ps1
# Per applicare:                 .\Installa_AI-LAB-V5_cognitive_fix.ps1 -Apply
# Per annullare dopo l'install:  .\Installa_AI-LAB-V5_cognitive_fix.ps1 -Rollback
# Non tocca launcher.py, server\app.py, runtime\master_loop.py ne' la produzione in esecuzione.
param([switch]$Apply, [switch]$Rollback)
$ErrorActionPreference = 'Stop'
$root = 'D:\AI-LAB-V5'
$py = Join-Path $root '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) {
    throw 'Repository atteso non trovato: D:\AI-LAB-V5 o .venv mancante'
}
$items = @(
    @{ Source='AI-LAB-V5_cognitive_loop.py';    Target='cognitive_core\cognitive_loop.py' },
    @{ Source='AI-LAB-V5_ai_lab_runtime.py';    Target='runtime\ai_lab_runtime.py' }
)

if ($Rollback) {
    $last = Get-ChildItem -LiteralPath $root -Directory -Filter 'backup_cognitive_fix_*' |
        Sort-Object Name -Descending | Select-Object -First 1
    if (-not $last) { throw 'Nessun backup backup_cognitive_fix_* trovato' }
    foreach ($item in $items) {
        Copy-Item -LiteralPath (Join-Path $last.FullName $item.Target) -Destination (Join-Path $root $item.Target) -Force
    }
    Write-Host "ROLLBACK_OK da $($last.FullName)" -ForegroundColor Green
    exit 0
}

foreach ($item in $items) {
    if (-not (Test-Path (Join-Path $PSScriptRoot $item.Source))) {
        throw "File sorgente mancante: $($item.Source)"
    }
    if (-not (Test-Path (Join-Path $root $item.Target))) {
        throw "File destinatario mancante: $($item.Target)"
    }
}
# Controllo sintassi dei sorgenti PRIMA di toccare il repository.
foreach ($item in $items) {
    & $py -c "import ast,sys; ast.parse(open(sys.argv[1], encoding='utf-8').read())" (Join-Path $PSScriptRoot $item.Source)
    if ($LASTEXITCODE -ne 0) { throw "Sintassi non valida: $($item.Source)" }
}
if (-not $Apply) {
    Write-Host 'Anteprima (nessuna modifica):' -ForegroundColor Cyan
    $items | ForEach-Object { Write-Host "$($_.Source) -> $root\$($_.Target)" }
    exit 0
}
$backup = Join-Path $root ('backup_cognitive_fix_' + (Get-Date -Format 'yyyyMMdd_HHmmss'))
New-Item -ItemType Directory -Path $backup -Force | Out-Null
foreach ($item in $items) {
    $saved = Join-Path $backup $item.Target
    New-Item -ItemType Directory -Path (Split-Path $saved) -Force | Out-Null
    Copy-Item -LiteralPath (Join-Path $root $item.Target) -Destination $saved -Force
}
try {
    foreach ($item in $items) {
        Copy-Item -LiteralPath (Join-Path $PSScriptRoot $item.Source) -Destination (Join-Path $root $item.Target) -Force
    }
    & $py -m py_compile (Join-Path $root 'cognitive_core\cognitive_loop.py') (Join-Path $root 'runtime\ai_lab_runtime.py')
    if ($LASTEXITCODE -ne 0) { throw 'Compilazione Python non riuscita' }
    # Il modulo deve importarsi con il venv reale (framework, mpc_core, ecc.).
    Push-Location $root
    try {
        & $py -c "import cognitive_core.cognitive_loop as c; print('DATA_DIR =', c.DATA_DIR)"
        if ($LASTEXITCODE -ne 0) { throw 'Import di cognitive_loop non riuscito' }
    } finally { Pop-Location }
    Write-Host "PATCH_OK. Backup: $backup" -ForegroundColor Green
    Write-Host 'Riavvia la produzione quando vuoi; verifica prima in staging: set AI_LAB_PROFILE=staging && python launcher.py' -ForegroundColor Yellow
}
catch {
    foreach ($item in $items) {
        Copy-Item -LiteralPath (Join-Path $backup $item.Target) -Destination (Join-Path $root $item.Target) -Force
    }
    throw "Installazione annullata; file ripristinati. Dettaglio: $_"
}
