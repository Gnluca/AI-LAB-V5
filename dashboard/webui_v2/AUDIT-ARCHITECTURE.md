# AI-LAB Command Center V7 — Audit e architettura

## Esito sintetico
Il pacchetto di partenza contiene una dashboard HTML/CSS/JavaScript esistente, ma l’archivio non è strutturato sotto `webui_v2/`: i file sono al livello radice e diverse voci usano separatori Windows incorporati nel nome. Nel pacchetto aggiornato i file frontend sono organizzati in `webui_v2/`, mantenendo il frontend e i componenti modulari come base.

## Audit UI/UX e componenti esistenti
- La pagina originale aveva un header informativo e cinque pannelli, senza sidebar o gerarchia coerente con il requisito V7; alcuni contenuti erano hard-coded e indicavano versioni V5.2/V2.
- La griglia CSS a tre colonne era parzialmente responsiva, ma non offriva l’architettura header/sidebar/main, una navigazione mobile o pattern coerenti per stato/caricamento/errori.
- `StatusPanel.js`, `MetricGauge.js`, `EventLogger.js`, `TaskCenter.js` e `apiHelper.js` erano moduli riusabili, ma con richieste fetch duplicate, timer indipendenti, gestioni del payload divergenti e componenti non completati (`CardBase.js`, `OverviewPage.html`, `SystemLogPage.html` vuoti).
- Le chiamate presenti nel vecchio codice non coincidevano con l’inventario API fornito: erano citati `/hardware`, `/runtime/master-loop`, `/runtime/cognitive-report` e `/runtime/feedback`, mentre `AI-LAB-API.md` elenca nove endpoint M1. L’implementazione V7 usa esclusivamente i nove percorsi documentati; non invia richieste POST e non aggiunge endpoint.

## Architettura proposta e realizzata
- `app.js`: orchestrazione unica, refresh manuale e polling ogni 15 secondi, aggiornamento coordinato dei pannelli e sospensione del polling quando la scheda è nascosta.
- `components/apiHelper.js`: allowlist dei nove endpoint e wrapper GET uniforme con timeout, gestione HTTP/JSON e risultato errore esplicito.
- `components/CardBase.js` e `components/utils.js`: rendering condiviso del payload e ricerca/normalizzazione dei campi. I valori remoti sono inseriti usando `textContent`, non interpretati come HTML.
- `components/StatusPanel.js`, `MetricGauge.js`, `EventLogger.js` e `DashboardPanels.js`: presentazione semantica, KPI, feed eventi e pannelli endpoint.
- Layout: header, sidebar, panoramica KPI, pannelli modulari e feed eventi; palette ufficiale `#0B1020`, `#131A2B`, `#00D4FF`, `#00FF88`, `#FFB800`, `#FF5B5B`, con breakpoint desktop/tablet/mobile.

## Tracciabilità endpoint → pannello
| Endpoint documentato | Pannello |
|---|---|
| `/status` | System Status; CPU, RAM, Disk, Ollama, Model e Runtime se presenti nel payload |
| `/agent/labmanager/status` | Governance Center |
| `/agent/labmanager/nodes` | Network Agent — nodi LabManager |
| `/agent/labmanager/events` | Event Stream |
| `/agent/memory/audit` | Memory Agent |
| `/agent/inventory/audit` | Inventory Agent |
| `/agent/knowledge/status` | Knowledge Base e KPI coverage |
| `/factory/status` | Factory e KPI agenti attivi se esposti |
| `/agent/network/discover` | Network Agent / service discovery e KPI nodi se esplicitati |

## Dati e assunzioni
Il file `AI-LAB-API.md` fornito elenca i percorsi, ma non definisce gli schemi JSON né include esempi di risposta. I pannelli mostrano il payload effettivamente restituito e associano i campi di riepilogo solo quando trovano chiavi semanticamente corrispondenti; altrimenti mostrano `N/D`. I KPI non sono simulati. Il valore di coverage numerico fra 0 e 1 è visualizzato come frazione percentuale (ad es. 0,9 → 90%), secondo la convenzione più comune per un campo ratio; verificare questa convenzione con lo schema backend. La voce “nodi connessi” è valorizzata solo se il payload dichiara esplicitamente un conteggio/campo di nodi connessi.

## Verifiche e limiti
È stata verificata staticamente la presenza di tutti e soli i nove percorsi dell’inventario, la mappatura dei pannelli richiesti, la presenza dei breakpoint responsive e l’integrità dell’archivio aggiornato. Non è stata eseguita una prova live contro il backend né una validazione visiva in browser; restano da verificare gli schemi reali dei payload, l’eventuale autenticazione/CORS del deployment e il comportamento sui dati reali.
