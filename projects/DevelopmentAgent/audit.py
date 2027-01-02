import os
from pathlib import Path

ROOT = Path(os.getenv("AI_LAB_ROOT", str(Path(__file__).resolve().parents[2])))

for file in ROOT.rglob("*.py"):
    print(file)