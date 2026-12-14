$repo = "E:\AI-LAB-Studio"

$backup = Join-Path `
    $repo `
    ".cleanup-backup\provider_cleanup_$(Get-Date -Format 'yyyyMMdd_HHmmss')"

New-Item `
    -ItemType Directory `
    -Path $backup `
    -Force | Out-Null

Copy-Item `
    "$repo\core\ollama_service.py" `
    $backup `
    -Force

Copy-Item `
    "$repo\providers\ollama_service.py" `
    $backup `
    -Force

@'
"""
Legacy compatibility wrapper.

Source Of Truth:
providers.ollama_provider
"""

from providers.ollama_provider import *

__all__ = [
    "OllamaProvider"
]
'@ | Set-Content `
    "$repo\core\ollama_service.py" `
    -Encoding UTF8