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

Windows PowerShell: eseguire `.\START_AI_LAB.bat` (PowerShell non cerca automaticamente i file nella directory corrente). Se `.venv` è assente, lo script richiama `install.bat`; un ambiente esistente non valido non viene cancellato automaticamente. `install.bat` aggiorna un ambiente valido oppure crea `.venv` se manca. L’applicazione non si configura per l’avvio automatico. `START_DASHBOARD.bat` è mantenuto solo come compatibilità e richiama il launcher unico; non avvia più una dashboard separata.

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
Invoke-RestMethod http://127.0.0.1:8000/control/loop
Invoke-RestMethod -Method Post -Headers @{"X-AI-LAB-Control"="1"} `
  -Uri http://127.0.0.1:8000/control/loop/start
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

L’installer usa Python 64-bit 3.11–3.13. Riutilizza `.venv` se l’interprete è compatibile e aggiorna le dipendenze senza cancellare l’ambiente o i dati applicativi. Se `.venv` è incompatibile, rinominarlo o copiarlo manualmente prima di ricrearlo.

La dashboard **File locali** consente upload e download di `.zip`, `.txt`, `.md`, `.py` e `.html`, fino a 25 MB per file. I file sono salvati in `data/uploads` (o `AI_LAB_DATA_DIR/uploads`); gli ZIP vengono validati ma mai estratti, e i file non vengono eseguiti. Le API di trasferimento sono limitate a localhost.

## Installazione Windows completa

Aprire PowerShell 5.1 come utente normale. Non utilizzare `start_ai_lab.vbs` per l’avvio
automatico; è una compatibilità legacy e non è necessario.

```powershell
Set-Location C:\percorso\AI-LAB-V5
.\install.bat
.\START_AI_LAB.bat
```

L’applicazione usa loopback (`127.0.0.1`) per impostazione predefinita. I componenti
manuali sono separati:

- API/dashboard: `.\START_AI_LAB.bat`
- Ciclo cognitivo una sola volta: endpoint `/control/loop/run-once`
- Loop continuo: endpoint `/control/loop/start`
- Arresto loop: endpoint `/control/loop/stop`
- Worker Node56 opzionale: avviare separatamente su loopback e porta 8001 con `python -m uvicorn framework.node56_worker:app --host 127.0.0.1 --port 8001`. Senza adapter registrati, le attività risultano `unavailable`.
- Ollama: avviare esplicitamente solo dall’applicazione di sistema già installata

Non configurare `.env` con token reali nel repository. Salvare valori locali nel file
`.env` ignorato da Git.

## Dual Node Control Center

Il pannello Dashboard può leggere lo stato di Node41 e Node56 dall’endpoint
canonico `GET /nodes/status`. L’adapter usa soltanto richieste `GET` verso
`/health`, `/system/status` e `/updates/available`, con timeout e token locale.
Non avvia Master Loop, Ollama, worker, aggiornamenti WinGet o reboot.

Configurazione PowerShell 5.1, da eseguire solo dopo aver verificato gli endpoint
autenticati sui nodi:

```powershell
$env:AI_LAB_NODE41_URL = "http://127.0.0.1:8765"
$env:AI_LAB_NODE56_URL = "http://192.168.1.56:8000"
$env:AI_LAB_NODE_TOKEN = Read-Host "Token nodo"
Invoke-RestMethod -Uri "http://127.0.0.1:8000/nodes/status" -Method Get
```

Il token deve essere fornito al processo in modo locale e non deve comparire in
query string, log o file tracciati. Per esposizioni oltre loopback sono
necessari TLS o VPN, autenticazione forte, allowlist LAN e firewall ristretto.
Il controllo WinGet resta in sola lettura; nessuna installazione o
`winget upgrade --all` viene eseguita dal repository.

## Ripristino

Prima di cambiare versione creare una copia di questi elementi:

```powershell
Copy-Item -Recurse data data-backup-$(Get-Date -Format yyyyMMdd-HHmmss)
Copy-Item -Recurse registry registry-backup-$(Get-Date -Format yyyyMMdd-HHmmss)
Copy-Item -Recurse knowledge knowledge-backup-$(Get-Date -Format yyyyMMdd-HHmmss)
```

Non includere `.venv`, database, memoria privata, `.env`, log o cartelle runtime nel
commit o nel rilascio.

Per tornare alla baseline precedente:

```powershell
git switch --detach origin/main
```

Questo lascia intatto il branch di implementazione, che può essere ripreso con
`git switch fix/canonical-runtime-stabilization`. Non eliminare o riscrivere il
branch `recovery/ai-lab-v5-local`.
