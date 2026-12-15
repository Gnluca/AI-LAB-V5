from dataclasses import dataclass

@dataclass
class ResourceSnapshot:

    cpu_percent: float

    ram_percent: float

    gpu_percent: float

    vram_percent: float

    gaming_active: bool

    ollama_online: bool

    ai_server_online: bool