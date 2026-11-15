# AI-LAB
## Audit Architetturale

Versione: 1.0

---

# Obiettivo

Analizzare lo stato attuale del progetto e individuare:

- componenti duplicati
- dipendenze incoerenti
- moduli obsoleti
- collegamenti mancanti

---

# Architettura Attuale

## Frontend

Possibili framework individuati:

- PyQt6
- Tkinter

Criticità:

- presenza di due stack GUI
- possibile duplicazione dei widget

Priorità:

ALTA

---

## Persistenza Dati

Componenti individuati:

- Database
- DatabaseManager

Criticità:

- responsabilità sovrapposte
- origine delle connessioni non univoca

Priorità:

ALTA

---

## Layer Modelli

Directory presenti:

- models
- storage

Criticità:

- possibile duplicazione entità
- dipendenze incrociate

Priorità:

MEDIA

---

## Ollama

Stato:

- integrato
- collegamento da verificare

Controlli richiesti:

- endpoint
- timeout
- health check
- gestione errori

Priorità:

ALTA

---

## Knowledge Base

Stato:

da verificare

Sintomi:

"Nessun frammento trovato nella knowledge base"

Possibili cause:

- indice mancante
- embeddings mancanti
- retriever non collegato

Priorità:

ALTA

---

## Migrazioni

Stato:

da verificare

Obiettivo:

una sola sorgente dello schema database

Priorità:

MEDIA

---

# Debito Tecnico

| Area | Problema | Priorità |
|--------|--------|--------|
| GUI | PyQt6 e Tkinter | Alta |
| Database | Database e DatabaseManager | Alta |
| Modelli | models/storage | Media |
| KB | retrieval incompleto | Alta |
| Migrazioni | struttura non unificata | Media |

---

# Obiettivi Fase 2

- scegliere il framework GUI ufficiale
- eliminare i moduli legacy
- definire il diagramma delle dipendenze