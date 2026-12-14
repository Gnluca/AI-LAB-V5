# AI-LAB Studio — Completamento Fase 4

Questo pacchetto contiene i file aggiornati per completare la **Fase 4** senza introdurre funzionalità di Fase 5 e senza modificare GUI, Chat o Ollama.

## File inclusi

1. `core/paths.py` — Definisce `DB_PATH = data/ai_lab_studio.sqlite3` come unico percorso database autorizzato.
2. `core/app_context.py` — Implementa `AppContext` esponendo:
   - `self.database` (`storage.database.DatabaseManager`)
   - `self.projects` (`ProjectRepository`)
   - `self.conversations` (`ConversationRepository`)
   - `self.messages` (`MessageRepository`)
   - `self.artifacts` (`ArtifactRepository`)
3. `app.py` — Aggiornato con `from core.app_context import AppContext`.
4. `verify_and_archive_fase4.py` — Esegue in sequenza:
   - Verifica degli attributi di persistenza su `AppContext` e del percorso `data/ai_lab_studio.sqlite3`.
   - Smoke test di avvio della GUI (`MainWindow`).
   - Solo a verifica superata, sposta (senza cancellare) `app_context.py` dalla root in `.cleanup-backup/fase4_<timestamp>/app_context.py` generando `manifest.json` con hash SHA-256.
