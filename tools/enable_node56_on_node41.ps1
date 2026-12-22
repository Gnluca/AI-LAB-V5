# Eseguire su NODE41 (D:\AI-LAB-V5) per attivare il collegamento verso Node56 (192.168.1.56:8000)
Set-Location "D:\AI-LAB-V5"
$envFile = Join-Path (Get-Location) ".env"

if (-not (Test-Path $envFile)) {
    Copy-Item ".env.example" $envFile
}

$content = Get-Content $envFile -Raw
if ($content -match "(?m)^AI_LAB_NODE56_ENABLED=") {
    $content = [regex]::Replace($content, "(?m)^AI_LAB_NODE56_ENABLED=.*", "AI_LAB_NODE56_ENABLED=1")
} else {
    $content = $content.TrimEnd() + "`r`nAI_LAB_NODE56_ENABLED=1`r`n"
}
Set-Content -Path $envFile -Value $content -NoNewline
Write-Host "AI_LAB_NODE56_ENABLED=1 impostato in .env. Riavvia AI-LAB con .\START_AI_LAB.bat"
