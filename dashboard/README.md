# AI-LAB 7.2

Runtime FastAPI per il laboratorio AI, con monitoraggio hardware, registro conoscenze, agenti e integrazione Ollama opzionale. Il progetto è stato normalizzato per Linux e Windows: esiste un solo entrypoint API (`server.app:app`) e i servizi opzionali funzionano in modalità degradata.

## Installazione

Linux/macOS:

```bash
./install.sh
cp .env.example .env  # opzionale: esportare le variabili desiderate
```

Windows PowerShell/cmd:

```powershell
.\\install.bat
```

## Avvio

```bash
./start.sh
```

Su Windows: `START_AI_LAB.bat`. L’installatore richiede Python 3.13 a 64 bit. In alternativa:

```bash
python -m uvicorn server.app:app --host 127.0.0.1 --port 8000
```

## Configurazione

Le impostazioni sono centralizzate in `ai_lab_config.py` e possono essere sovrascritte tramite `.env`/variabili d’ambiente: `AI_LAB_HOST`, `AI_LAB_PORT`, `AI_LAB_VERSION`, `AI_LAB_CORS_ORIGINS`, `OLLAMA_URL`, `OLLAMA_MODEL`, `OLLAMA_TIMEOUT`, `AI_LAB_NODE56_URL` e `AI_LAB_NODE_TIMEOUT`.

## Verifica

```bash
python -m compileall -q .
python -m pytest -q
curl http://127.0.0.1:8000/health
```

Ollama e Node56 non sono obbligatori per avviare l’API: se non raggiungibili, lo stato viene riportato come offline/degraded senza bloccare il servizio.


## Dashboard Control Center
Avvia `START_AI_LAB.bat` e apri `http://127.0.0.1:8000/dashboard/`. Dettagli: `DASHBOARD_CONTROL_CENTER.md`.
