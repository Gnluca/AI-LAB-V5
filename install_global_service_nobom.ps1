<#
.SYNOPSIS
Installa e avvia "AI-LAB Resource Discovery Engine" in background invisibile su Windows
senza finestra console o GUI.
#>

[CmdletBinding()]
param(
    [string]$ProjectRoot = "",
    [string]$ServiceName = "AILABResourceDiscovery",
    [string]$DisplayName = "AI-LAB Resource Discovery Engine",
    [switch]$UseScmService
)

$ErrorActionPreference = "Stop"

if ([string]::IsNullOrWhiteSpace($ProjectRoot)) {
    if (-not [string]::IsNullOrWhiteSpace($PSScriptRoot)) {
        $ProjectRoot = $PSScriptRoot
    } elseif (-not [string]::IsNullOrWhiteSpace($MyInvocation.MyCommand.Path)) {
        $ProjectRoot = Split-Path -Path $MyInvocation.MyCommand.Path -Parent
    } else {
        $ProjectRoot = (Get-Location).Path
    }
}

if (-not (Test-Path (Join-Path $ProjectRoot "resource_discovery")) -and (Test-Path (Join-Path $ProjectRoot "..\app.py"))) {
    $ProjectRoot = (Resolve-Path (Join-Path $ProjectRoot "..")).Path
}

if ([string]::IsNullOrWhiteSpace($ServiceName)) {
    $ServiceName = "AILABResourceDiscovery"
}
if ([string]::IsNullOrWhiteSpace($DisplayName)) {
    $DisplayName = "AI-LAB Resource Discovery Engine"
}

$currentPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $currentPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Write-Warning "Riavvio dello script con privilegi di Amministratore..."
    $argList = @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", "`"$PSCommandPath`"",
        "-ProjectRoot", "`"$ProjectRoot`"",
        "-ServiceName", "`"$ServiceName`"",
        "-DisplayName", "`"$DisplayName`""
    )
    if ($UseScmService) {
        $argList += "-UseScmService"
    }
    Start-Process -FilePath "powershell.exe" -Verb RunAs -ArgumentList $argList | Out-Null
    exit 0
}

Set-Location -Path $ProjectRoot

$pythonCandidates = @(
    (Join-Path $ProjectRoot ".venv\Scripts\python.exe"),
    "C:\Users\lucaa\AppData\Local\Programs\Python\Python314\python.exe",
    (Get-Command python.exe -ErrorAction SilentlyContinue | Select-Object -ExpandProperty Source)
) | Where-Object { $_ -and (-not [string]::IsNullOrWhiteSpace($_)) -and (Test-Path $_) }

if (-not $pythonCandidates -or $pythonCandidates.Count -eq 0) {
    throw "Interprete Python non trovato in '$ProjectRoot'."
}

$pythonExe = [string]$pythonCandidates[0]
$pythonwCandidate = Join-Path (Split-Path -Path $pythonExe -Parent) "pythonw.exe"
$pythonwExe = if (Test-Path $pythonwCandidate) { [string]$pythonwCandidate } else { $pythonExe }

$utf8NoBom = New-Object System.Text.UTF8Encoding($false)

Write-Host "[1/4] ProjectRoot : $ProjectRoot" -ForegroundColor Cyan
Write-Host "[1/4] Python      : $pythonExe" -ForegroundColor Cyan
Write-Host "[1/4] Pythonw     : $pythonwExe" -ForegroundColor Cyan

foreach ($dirPath in @(
    (Join-Path $ProjectRoot "resource_discovery"),
    (Join-Path $ProjectRoot "legacy\resource_discovery"),
    (Join-Path $ProjectRoot "data"),
    (Join-Path $ProjectRoot "logs")
)) {
    if (-not (Test-Path $dirPath)) {
        New-Item -ItemType Directory -Path $dirPath -Force | Out-Null
    }
}

$serviceScript = Join-Path $ProjectRoot "resource_discovery\windows_service.py"
$serviceConfig = Join-Path $ProjectRoot "resource_discovery\service_config.json"

if (Test-Path $serviceConfig) {
    $rawCfg = [System.IO.File]::ReadAllText($serviceConfig, [System.Text.Encoding]::UTF8).TrimStart([char]0xFEFF)
    $cfg = $rawCfg | ConvertFrom-Json
    $cfg.paths.project_root = $ProjectRoot
    $cfg.paths.package_dir = (Join-Path $ProjectRoot "resource_discovery")
    $cfg.paths.legacy_dir = (Join-Path $ProjectRoot "legacy\resource_discovery")
    $cfg.paths.data_dir = (Join-Path $ProjectRoot "data")
    $cfg.paths.logs_dir = (Join-Path $ProjectRoot "logs")
    $cfg.paths.state_file = (Join-Path $ProjectRoot "data\discovered_resources.json")
    $cfg.paths.log_file = (Join-Path $ProjectRoot "logs\resource_discovery_service.log")
    $jsonOut = ($cfg | ConvertTo-Json -Depth 10) + "`n"
    [System.IO.File]::WriteAllText($serviceConfig, $jsonOut, $utf8NoBom)
}

$installedScm = $false
if ($UseScmService) {
    & $pythonExe -c "import win32serviceutil, servicemanager" 2>$null
    if ($LASTEXITCODE -eq 0) {
        Write-Host "[2/4] Registrazione servizio SCM '$ServiceName'..." -ForegroundColor Green
        $existingSvc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
        if ($existingSvc) {
            if ($existingSvc.Status -ne "Stopped") {
                Stop-Service -Name $ServiceName -Force -ErrorAction SilentlyContinue
            }
            & $pythonExe "`"$serviceScript`"" remove | Out-Null
            Start-Sleep -Seconds 1
        }

        & $pythonExe "`"$serviceScript`"" --startup auto install
        if ($LASTEXITCODE -eq 0 -and (Get-Service -Name $ServiceName -ErrorAction SilentlyContinue)) {
            sc.exe description $ServiceName "Servizio globale in background (headless) per AI-LAB Resource Discovery Engine." | Out-Null
            sc.exe failure $ServiceName reset= 86400 actions= restart/5000/restart/10000/restart/30000 | Out-Null
            Write-Host "[3/4] Avvio servizio SCM '$ServiceName'..." -ForegroundColor Green
            Start-Service -Name $ServiceName
            $svcNow = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
            Write-Host "[4/4] Stato SCM: $($svcNow.Status) | StartType: $($svcNow.StartType)" -ForegroundColor Cyan
            $installedScm = $true
        } else {
            Write-Warning "Registrazione SCM non riuscita; uso SYSTEM Scheduled Task invisibile."
        }
    }
}

if (-not $installedScm) {
    Write-Host "[2/4] Registrazione attività globale invisibile '$ServiceName' (SYSTEM, avvio Windows)..." -ForegroundColor Green
    $existingTask = Get-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
    if ($existingTask) {
        Stop-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
        Unregister-ScheduledTask -TaskName $ServiceName -Confirm:$false
    }

    $argString = "`"$serviceScript`" --headless --config `"$serviceConfig`""
    $action = New-ScheduledTaskAction -Execute $pythonwExe -Argument $argString -WorkingDirectory $ProjectRoot
    $trigger = New-ScheduledTaskTrigger -AtStartup
    $principal = New-ScheduledTaskPrincipal -UserId "SYSTEM" -LogonType ServiceAccount -RunLevel Highest
    $settings = New-ScheduledTaskSettingsSet `
        -AllowStartIfOnBatteries `
        -DontStopIfGoingOnBatteries `
        -StartWhenAvailable `
        -Hidden `
        -ExecutionTimeLimit ([TimeSpan]::Zero) `
        -RestartCount 999 `
        -RestartInterval (New-TimeSpan -Minutes 1)

    Register-ScheduledTask `
        -TaskName $ServiceName `
        -Description $DisplayName `
        -Action $action `
        -Trigger $trigger `
        -Principal $principal `
        -Settings $settings `
        -Force | Out-Null

    Write-Host "[3/4] Avvio in background invisibile..." -ForegroundColor Green
    Start-ScheduledTask -TaskName $ServiceName
    Start-Sleep -Seconds 2
    $taskNow = Get-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
    Write-Host "[4/4] Stato Task: $($taskNow.State) (nessuna finestra a schermo)" -ForegroundColor Cyan
}

Write-Host ""
Write-Host "Endpoint attivi:" -ForegroundColor Green
Write-Host "  - http://127.0.0.1:8765/api/health"
Write-Host "  - http://127.0.0.1:8765/api/status"
Write-Host "  - Log: $(Join-Path $ProjectRoot 'logs\resource_discovery_service.log')"
