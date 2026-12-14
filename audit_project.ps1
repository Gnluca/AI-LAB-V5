Write-Host "=== AUDIT AI-LAB ==="

python --version

Get-ChildItem -Recurse -Filter *.py |
ForEach-Object {

    try {
        python -m py_compile $_.FullName
    }
    catch {
        Write-Host "[ERRORE]" $_.FullName
    }

}

Get-CimInstance Win32_Process |
Where-Object {
    $_.Name -eq "python.exe"
} |
Select ProcessId,CommandLine

netstat -ano |
findstr LISTENING

Write-Host "=== FINE AUDIT ==="