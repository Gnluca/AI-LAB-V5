"""AI-LAB Gaming Detector."""
from __future__ import annotations
import os
from dataclasses import dataclass
from datetime import datetime, timezone
try: import psutil
except ImportError: psutil=None
DEFAULT_GAMES=("cs2.exe","valorant-win64-shipping.exe","eldenring.exe","r5apex.exe","fortniteclient-win64-shipping.exe","game_scarlett_master.exe")
@dataclass
class GamingStatus:
    active: bool
    process: str | None
    timestamp: str
    policy: str="pause_cognitive_cycle"
class GamingDetector:
    def __init__(self,games=None):
        configured=os.getenv("AI_LAB_GAME_PROCESSES","")
        selected=games if games is not None else (configured.split(",") if configured.strip() else DEFAULT_GAMES)
        self.games={str(name).strip().lower() for name in selected if str(name).strip()}
    def detect(self):
        active_process=None
        if psutil is not None:
            try:
                for process in psutil.process_iter(["name"]):
                    name=(process.info.get("name") or "").lower()
                    if name in self.games: active_process=name; break
            except psutil.Error: pass
        return GamingStatus(active_process is not None,active_process,datetime.now(timezone.utc).isoformat())
if __name__=="__main__": print(GamingDetector().detect())
