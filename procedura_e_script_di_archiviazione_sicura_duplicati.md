# Piano di Archiviazione Sicura dei Duplicati — AI-LAB-Studio

Questo documento definisce la procedura sicura per completare la bonifica della directory principale (`AI-LAB-Studio/`) iniziata con `.cleanup-backup/20261115T213700Z/`, spostando i file residui e duplicati in un archivio datato **senza alcuna eliminazione definitiva** e con generazione di un file manifesto (`manifest.json`) per il ripristino immediato.

---

## 1. Inventario dei File da Archiviare / Riallocare

### A. Duplicati certi nella Root (da spostare in `.cleanup-backup/`)
Questi file esistono già nelle rispettive cartelle canoniche (`core/`, `models/`, `storage/`):

| File nella Root | File Canonico Attivo | Azione Consigliata |
| :--- | :--- | :--- |
| `001_initial.sql` | `storage/001_initial.sql` | Archivia in backup |
| `001_initial (1).sql` | `storage/001_initial.sql` | Archivia in backup |
| `app_context.py` | `core/app_context.py` | Archivia in backup |
| `artifact.py.py` | `models/artifact.py` | Archivia in backup (refuso estensione) |
| `conversation.py` | `models/conversation.py` | Archivia in backup |
| `message.py` | `models/message.py` | Archivia in backup |
| `project.py` | `models/project.py` | Archivia in backup |
| `database_manager.py` | `storage/database.py` | Archivia in backup (verificare prima gli import) |

### B. Test nella Root (da migrare in `tests/`)
| File nella Root | Destinazione Canonica | Azione Consigliata |
| :--- | :--- | :--- |
| `test_app_context.py` | `tests/test_app_context.py` | Copia in `tests/` e archivia l'originale |
| `test_storage.py` | `tests/test_storage.py` | Copia in `tests/` e archivia l'originale |

### C. Nuovi Moduli nella Root (da non archiviare, ma riordinare)
I seguenti file sono stati introdotti di recente nella root e **non** vanno archiviati come duplicati, bensì spostati nei package di competenza dopo aver aggiornato gli import:
* `chat_service.py` $\rightarrow$ `core/chat_service.py`
* `conversation_service.py` $\rightarrow$ `core/conversation_service.py`
* `chat_widget.py` $\rightarrow$ `widgets/chat_widget.py`

---

## 2. Script Python per l'Archiviazione Sicura (`archive_remaining_duplicates.py`)

Salva ed esegui questo script dalla root di `AI-LAB-Studio`. Lo script:
1. Calcola l'hash `SHA-256` di ogni file prima dello spostamento.
2. Verifica se il file nella root è identico o diverso rispetto alla versione canonica.
3. Sposta i duplicati in `.cleanup-backup/<TIMESTAMP>/` mantenendo i metadati.
4. Genera un `manifest.json` per consentire il rollback automatico.

```python
import hashlib
import json
import shutil
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent
TIMESTAMP = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
BACKUP_DIR = ROOT / ".cleanup-backup" / TIMESTAMP

# Mappa: file_nella_root -> file_canonico_di_riferimento
DUPLICATE_CANDIDATES = {
    "001_initial.sql": "storage/001_initial.sql",
    "001_initial (1).sql": "storage/001_initial.sql",
    "app_context.py": "core/app_context.py",
    "artifact.py.py": "models/artifact.py",
    "conversation.py": "models/conversation.py",
    "message.py": "models/message.py",
    "project.py": "models/project.py",
    "database_manager.py": "storage/database.py",
}

TEST_FILES = [
    "test_app_context.py",
    "test_storage.py",
]


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(8192), b""):
            h.update(chunk)
    return h.hexdigest()


def safe_archive(dry_run: bool = True) -> None:
    manifest = {
        "timestamp_utc": TIMESTAMP,
        "dry_run": dry_run,
        "archived_files": [],
        "migrated_tests": [],
    }

    if not dry_run:
        BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    # 1. Archiviazione duplicati nella root
    for root_rel, canonical_rel in DUPLICATE_CANDIDATES.items():
        src = ROOT / root_rel
        canonical = ROOT / canonical_rel

        if not src.exists():
            continue

        src_hash = sha256_file(src)
        can_hash = sha256_file(canonical) if canonical.exists() else None
        is_identical = (src_hash == can_hash)

        entry = {
            "source": root_rel,
            "canonical_reference": canonical_rel,
            "identical_to_canonical": is_identical,
            "sha256": src_hash,
            "backup_destination": f".cleanup-backup/{TIMESTAMP}/{root_rel}",
        }
        manifest["archived_files"].append(entry)

        print(f"[{'DRY-RUN' if dry_run else 'ARCHIVIATO'}] {root_rel} -> identico={is_identical}")

        if not dry_run:
            shutil.move(str(src), str(BACKUP_DIR / root_rel))

    # 2. Migrazione sicura dei file di test in tests/
    tests_dir = ROOT / "tests"
    for test_rel in TEST_FILES:
        src = ROOT / test_rel
        if not src.exists():
            continue

        dst = tests_dir / test_rel
        src_hash = sha256_file(src)

        if not dry_run:
            tests_dir.mkdir(exist_ok=True)
            if not dst.exists():
                shutil.copy2(str(src), str(dst))
            shutil.move(str(src), str(BACKUP_DIR / test_rel))

        manifest["migrated_tests"].append({
            "source": test_rel,
            "target": f"tests/{test_rel}",
            "backup": f".cleanup-backup/{TIMESTAMP}/{test_rel}",
            "sha256": src_hash,
        })
        print(f"[{'DRY-RUN' if dry_run else 'TEST MIGRATO'}] {test_rel} -> tests/{test_rel}")

    if not dry_run:
        manifest_path = BACKUP_DIR / "manifest.json"
        manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
        print(f"\nBackup completato. Manifesto salvato in: {manifest_path}")
    else:
        print("\nModalità DRY-RUN completata. Imposta dry_run=False per eseguire lo spostamento.")


if __name__ == "__main__":
    # Esegui prima in simulazione; cambia in False per applicare le modifiche
    safe_archive(dry_run=True)
```

---

## 3. Verifiche Post-Archiviazione

Dopo aver eseguito lo script con `dry_run=False`, verifica che non vi siano import rotti eseguendo:

```bash
python -m unittest discover -s tests
python app.py
```

In caso di anomalie, ogni file può essere ripristinato istantaneamente copiandolo da `.cleanup-backup/<TIMESTAMP>/` nella root del progetto.