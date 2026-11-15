from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT_DIR / "data"
STORAGE_DIR = ROOT_DIR / "storage"

# Vincolo Fase 4: unico database autorizzato
DB_PATH = DATA_DIR / "ai_lab_studio.sqlite3"
INITIAL_SCHEMA_PATH = STORAGE_DIR / "001_initial.sql"
