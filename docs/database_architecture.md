# Database Architecture

## Obiettivo

Centralizzare la persistenza dei dati.

---

## Componenti

DatabaseManager

Repositories

Migrations

Models

---

## Flusso

UI
 ↓
AppContext
 ↓
Repository
 ↓
DatabaseManager
 ↓
SQLite

---

## Regole

- nessun accesso diretto al database dalla UI
- nessuna query SQL nei widget
- tutte le operazioni passano dai repository
