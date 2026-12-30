# AI-LAB 7.3

AI-LAB viene avviato con un **launcher unico** che coordina AI-Server e Dashboard. Il launcher evita gli avvii duplicati, registra errori e arresti in `logs/launcher.log`, osserva `/runtime/cognitive-report` e chiude soltanto i processi figli avviati da AI-LAB.

## Installazione

Linux/macOS:

```bash
./install.sh
cp .env.example .env  # opzionale
```

Windows PowerShell/cmd:

```powershell
.\install.bat
```

## Avvio unico

Linux/macOS:

```bash
./start.sh
```

Windows PowerShell: eseguire `.\START_AI_LAB.bat` (PowerShell non cerca automaticamente i file nella directory corrente). Se `.venv` è assente o corrotto, lo script richiama automaticamente `install.bat`. Il file `start_ai_lab.vbs` consente l’avvio nascosto. `START_DASHBOARD.bat` è mantenuto solo come compatibilità e richiama il launcher unico; non avvia più una dashboard separata.

Servizi predefiniti:

- AI-Server: `http://127.0.0.1:8000`
- Dashboard: `http://127.0.0.1:8780`
- Report cognitivo: `GET /runtime/cognitive-report`
- Log launcher: `logs/launcher.log`

## Gestione processi e arresto

Il launcher controlla le porte prima di avviare ciascun servizio e usa un lock in `data/launcher.lock` più il PID in `data/launcher.pid`. Se un servizio è già attivo, non viene creato un duplicato. Con `Ctrl+C`, SIGTERM o chiusura del launcher vengono terminati esclusivamente i processi AI-Server/Dashboard creati da quella sessione; gli altri processi Python non vengono toccati.

API e dashboard partono manualmente. Il Master Loop e i worker restano spenti
per impostazione predefinita. Ollama non viene scaricato o avviato dal launcher.

PowerShell 5.1 da Windows, nella cartella del repository:

```powershell
Set-Location C:\percorso\AI-LAB-V5
.\START_AI_LAB.bat
Invoke-RestMethod http://127.0.0.1:8000/health
Invoke-RestMethod http://127.0.0.1:8000/runtime/cycle-health
Invoke-RestMethod -Method Post -Headers @{"X-AI-LAB-Control"="1"} `
  -Uri http://127.0.0.1:8000/control/loop/run-once
Invoke-RestMethod -Method Post -Headers @{"X-AI-LAB-Control"="1"} `
  -Uri http://127.0.0.1:8000/control/loop/stop
```

Per avviare il loop continuo usare `/control/loop/start`; per un solo ciclo usare
`/control/loop/run-once`. Entrambe le azioni richiedono il controllo locale o un
token remoto configurato. Il loop cooperative stop si ottiene tramite
`/control/loop/stop` oppure con `Ctrl+C` nel launcher.

## Gaming Mode

`AI_LAB_GAMING_MODE=auto` rileva i processi elencati in `AI_LAB_GAME_PROCESS_NAMES`. Quando un gioco è attivo, il launcher scrive `data/gaming_status.json` e il master loop sospende il ciclo cognitivo; il controllo riprende quando il gioco termina. È possibile usare `on` per forzare la pausa o `off` per disattivarla. L’intervallo di sicurezza è configurabile con `AI_LAB_GAMING_CYCLE_INTERVAL`.

## Configurazione

Le variabili principali sono in `.env.example`: host e porte, intervallo di monitoraggio, gaming mode, intervallo del ciclo cognitivo, Ollama e Node56. Per non aprire automaticamente il browser impostare `AI_LAB_OPEN_BROWSER=0`.

## Verifica

```bash
python -m compileall -q .
python -m pytest -q
curl http://127.0.0.1:8000/health
curl http://127.0.0.1:8000/runtime/cognitive-report
```


## Nota Windows

L’installer ricrea sempre `.venv` usando Python 64-bit 3.11–3.13. Questa ricreazione è intenzionale: evita l’errore `ImportError: cannot import name ArgsKwargs from pydantic_core` causato da ambienti virtuali copiati, corrotti o creati con Python 32-bit/una versione diversa.
