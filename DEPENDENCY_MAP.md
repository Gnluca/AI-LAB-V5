# AI-LAB-Studio - Dependency Map

## Dependency Flow

API
↓
Services
↓
Providers
↓
Memory
↓
Database

---

## Livelli Architetturali

### Layer 1 - Entry Point

Responsabilità:

- Ricezione richieste
- Routing
- Serializzazione

Componenti:

api/

Dipendenze Consentite:

✅ services

Dipendenze Vietate:

❌ database
❌ providers diretti

---

### Layer 2 - Services

Responsabilità:

- Business Logic
- Workflow
- Orchestrazione

Componenti:

services/

Dipendenze Consentite:

✅ providers
✅ memory
✅ models

Dipendenze Vietate:

❌ api

---

### Layer 3 - Providers

Responsabilità:

- Accesso modelli AI

Componenti:

providers/

Dipendenze Consentite:

✅ config

Dipendenze Vietate:

❌ services
❌ api

---

### Layer 4 - Memory

Responsabilità:

- Gestione contesto
- Memoria breve
- Memoria persistente

Componenti:

memory/

Dipendenze Consentite:

✅ database

---

### Layer 5 - Database

Responsabilità:

- Persistenza

Componenti:

database/

Non deve dipendere da alcun layer superiore.

---

## Architettura Target

app.py
↓
api/
↓
services/
↓
providers/
↓
memory/
↓
database/

---

## C++ Layer

cpp/

Utilizzo:

services
↓
bindings
↓
cpp

La logica C++ non deve essere importata direttamente dalle API.

---

## Regole

1. Nessun import circolare.
2. Nessun service importa api.
3. Nessun provider importa services.
4. Database indipendente.
5. C++ accessibile solo tramite servizi dedicati.