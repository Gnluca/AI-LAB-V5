# Control Center — Fase 2

Servizio residente headless (nessun Qt, nessun Flask/FastAPI) con API REST in sola libreria standard.

```text
ControlCenter
├── HealthMonitor     Ollama (/api/tags, /api/ps, /api/version) · nvidia-smi · Memory · RAG · EventBus
├── CognitiveCycle    OBSERVE → ANALYZE → PLAN → EXECUTE → VERIFY → LEARN → MEMORY
├── EventBus          pub/sub thread-safe, topic gerarchici (cycle.*, health.updated, ...)
├── MemoryService     adattatore su src.memory.MemoryManager
├── RagService        adattatore su core.rag_service.KnowledgeRetriever
├── OllamaClient      client HTTP minimale (models, running, version, generate)
└── DashboardAPI      http.server.ThreadingHTTPServer (127.0.0.1:8765)
```

## Avvio

```powershell
python -m src.control_center                 # dalla root del repository
.\run_control_center.ps1 -Port 8765 -Token SEGRETO
```

Opzioni: `--host --port --ollama-url --db-path --interval --token --log-level`.
Il bind su un host diverso da loopback è rifiutato se manca `--token`.
Con token, tutti gli endpoint tranne `/api/health` richiedono `Authorization: Bearer <token>`.
Postman / Insomnia: importare `docs/control_center.postman_collection.json`.

Per renderlo un vero servizio Windows (avvio al boot) senza nuove dipendenze: Utilità di pianificazione
(trigger "All'avvio", azione `run_control_center.ps1`) oppure NSSM. Un servizio nativo richiederebbe `pywin32`: non introdotto.

## API

| Metodo | Path | Note |
|---|---|---|
| GET | `/api/health` | 200 se in esecuzione, 503 se fermo. Pubblico. |
| GET | `/api/status[?refresh=true]` | Stato completo (cache; `refresh` forza i check). |
| GET | `/api/ollama/models` | Modelli installati + caricati; 503 `ollama_unreachable` se offline. |
| POST | `/api/cycle/run` | `{query, generate, model, wait}`. Default asincrono → 202 + `Location`; `wait:true` → 200 con il risultato. |
| GET | `/api/task/{id}` | `queued` → `running` → `completed`/`failed`, con `result` per fase. |
| POST | `/api/memory/store` | `{key, value, tags}` → 201. |
| POST | `/api/rag/search` | `{query, project_id, top_k}`. `top_k` può solo ridurre il limite del retriever. |

Errori: `{"error": {"code", "message"}}` con 400/401/404/405/409/413/503/500 (il 500 non espone dettagli).

## Problemi trovati (e correzione)

| # | Problema | Evidenza | Correzione |
|---|---|---|---|
| 1 | `cognitive_cycle.py` e `control_center.py` non compilano | `IndentationError` | Riscritti |
| 2 | `ServerState` definita due volte: la seconda sovrascrive la prima e perde `as_dict()` | `server_state.py` | Una sola classe, thread-safe |
| 3 | Import non package-safe | `from server_state import ...` | Import relativi + test di regressione |
| 4 | `dashboard_api.py` non esiste nello zip | `src/control_center/` | Creato (stdlib) |
| 5 | Il ciclo restituiva solo stringhe fisse (`"planned"`, `"executed"`, `"learning"`) | `task_dispatcher.py` | Ogni fase invoca un servizio e restituisce dati |
| 6 | `EventBus` è un `QObject` senza `publish()`, ma `MemoryManager` di `AppContext` lo chiama | `core/event_bus.py` | Bus headless in `src/control_center/event_bus.py`, ponte verso il bus Qt per `health.updated` |
| 7 | `RAG.search()` non esiste: il retriever espone `retrieve(project_id, query)` | `core/rag_service.py` | `RagService` adatta le due firme |
| 8 | Due `MemoryManager` diversi (`src/memory` e uno inline in `AppContext`) | `core/app_context.py` | `AppContext` usa `src.memory.MemoryManager`, esteso con `store/get/search/stats` e limite record |
| 9 | Monitor GPU: nessun driver/CUDA, nessun fallback Windows, errori ingoiati | `health_monitor.py` | Driver, CUDA, percorsi Windows, motivo dell'errore in `gpu_error` |
| 10 | `datetime.utcnow()` deprecato in Python 3.12 | `server_state.py` | `datetime.now(timezone.utc)` |
| 11 | `ConfigValidator` richiede `src/rag` e `config`, che non esistono | `config_validator.py` | Elenco allineato al repository |
| 12 | `__init__.py` nella root è una copia disallineata di `models/__init__.py`: **pytest 9 non riesce a raccogliere i test** | errore di collezione | Eliminato |
| 13 | `.gitignore` contiene testo PowerShell letterale (`@" ... "@ \| Out-File`) | `.gitignore` | Riscritto |
| 14 | `providers/ollama_provider.py` è un finto provider: `generate()` restituisce una stringa inventata | codice | **Non toccato** (è importato da `cpp/tests/test_providers.py`): vedi piano |

## Da decidere (non modificato)

- **PyQt6 vs PySide6.** `README.md`, ADR-001 e 18 file usano PyQt6; solo `app.py` e `verify_and_archive_fase4.py` importano PySide6. Mescolare i due binding non funziona: o si porta `app.py` a PyQt6 (una riga) o si migra tutto. `requirements.txt` resta `PyQt6` + `requests`.
- **Test preesistenti rotti** (identici sul codice originale): 4 in `tests/test_rag_grounding.py` (si aspettano `EMPTY_INDEX`/`NO_MATCH` ma `KnowledgeRetriever.retrieve` restituisce sempre `OK` come da suo docstring); `test_app_context.py` e `test_storage.py` in root usano API che non esistono più (`AppContext(..., workers=1)`, `from storage import Database`).
- **Duplicati**: `rag/` è identico a `core/` (ma `cpp/tests/test_rag.py` e `tools/repository_audit.py` lo richiedono); `app_context_old.py`; `project.py`/`conversation.py`/`message.py` in root (wrapper temporanei); `core/ollama_service.py` vs `providers/ollama_service.py`.

## Piano di migrazione

1. Applicare la patch (o copiare i file) ed eseguire `pip install -r requirements-dev.txt` e `python -m pytest`.
2. Avviare `python -m src.control_center` con Ollama attivo e importare la collection in Postman: `health` → `status?refresh=true` → `ollama/models`.
3. Su Windows verificare `gpu_name`, `gpu_driver`, `cuda_version`, `vram_*` in `/api/status` (non testato su hardware reale).
4. Avviare la GUI: `AppContext` avvia/ferma il Control Center; verificare che `health_status_changed` aggiorni la status bar.
5. Decidere PyQt6/PySide6 e sistemare i test legacy; poi eliminare i duplicati elencati sopra.

## Piano test

`python -m pytest` (`pytest.ini`: `testpaths = tests`, `pythonpath = .`). Nessuna rete, GPU o Qt richiesti.
`test_health_monitor.py` (Ollama/GPU con doppi), `test_cognitive_cycle.py` (le 7 fasi invocano davvero i servizi, guasti, MEMORY sempre eseguita),
`test_control_center.py` (lifecycle, worker, serializzazione, import, adattatori), `test_api.py` (tutti gli endpoint, validazione, auth, HTTP reale su porta effimera).
Manuale: Ollama spento/acceso, `nvidia-smi` assente, token errato, `stop` con cicli in coda.

## Limiti noti

- La memoria è **volatile**: i record spariscono al riavvio (limite 10 000, i più vecchi vengono scartati). La persistenza su SQLite non è implementata.
- EXECUTE sa fare solo `refresh_health` e `generate_answer`; non avvia né ripara Ollama.
- I cicli sono serializzati; `wait:true` blocca il thread HTTP per tutta la durata (con `generate`, fino al timeout Ollama di 180 s).
- Il monitor GPU legge la prima GPU; le altre sono ignorate.
