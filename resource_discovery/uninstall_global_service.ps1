<#
.SYNOPSIS
Arresta e rimuove il servizio globale Windows "AI-LAB Resource Discovery Engine".
#>

[CmdletBinding()]
param(
    [string]$ProjectRoot = $PSScriptRoot,
    [string]$ServiceName = "AILABResourceDiscovery"
)

$ErrorActionPreference = "SilentlyContinue"

$currentPrincipal = New-Object Security.Principal.WindowsPrincipal([Security.Principal.WindowsIdentity]::GetCurrent())
if (-not $currentPrincipal.IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)) {
    Start-Process powershell.exe -Verb RunAs -ArgumentList @(
        "-NoProfile",
        "-ExecutionPolicy", "Bypass",
        "-File", "`"$PSCommandPath`"",
        "-ProjectRoot", "`"$ProjectRoot`""
    )
    exit 0
}

$svc = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
if ($svc) {
    Stop-Service -Name $ServiceName -Force
    sc.exe delete $ServiceName | Out-Null
    Write-Host "Servizio Windows SCM '$ServiceName' arrestato e rimosso." -ForegroundColor Yellow
}

$task = Get-ScheduledTask -TaskName $ServiceName -ErrorAction SilentlyContinue
if ($task) {
    Stop-ScheduledTask -TaskName $ServiceName
    Unregister-ScheduledTask -TaskName $ServiceName -Confirm:$false
    Write-Host "Task globale invisibile '$ServiceName' arrestato e rimosso." -ForegroundColor Yellow
}

Write-Host "Rimozione completata." -ForegroundColor Green
