# CORE_BOUNDARIES.md

# AI-LAB Core Boundaries

Version: 1.0

Status: Approved Foundation Architecture

Parent Document:

AI-LAB Core Architecture v1

---

# Scopo

Questo documento definisce il perimetro ufficiale del Core AI-LAB.

Obiettivo:

evitare che il Core diventi un contenitore generico di funzionalità.

Regola fondamentale:

> Se la rimozione di un componente impedisce ad AI-LAB di esistere o funzionare, il componente appartiene al Core.

> Se il componente può essere sostituito senza modificare il funzionamento fondamentale della piattaforma, il componente NON appartiene al Core.

---

# Definizione di Core

Il Core rappresenta l'insieme minimo di servizi permanenti che consentono ad AI-LAB di:

- esistere
- conoscere sé stesso
- mantenere stato
- coordinare agenti
- coordinare nodi
- esporre servizi

Tutto ciò che non soddisfa uno di questi requisiti è classificato come applicazione oppure estensione.

---

# Componenti Ufficiali del Core

## Runtime Service

Tipo:

CORE

Missione:

controllare il ciclo di vita della piattaforma.

Responsabilità:

- startup
- shutdown
- monitoring
- scheduler
- health status
- heartbeat

Esempi attuali:

- runtime engine
- health monitor
- runtime metrics

Priorità:

CRITICA

---

## Knowledge Service

Tipo:

CORE

Missione:

custodire tutta la conoscenza della piattaforma.

Responsabilità:

- indicizzazione
- classificazione
- ricerca
- relazioni

Domini gestiti:

- systems
- nodes
- services
- agents
- projects
- goals
- documents

Priorità:

CRITICA

---

## Memory Service

Tipo:

CORE

Missione:

fornire memoria persistente.

Responsabilità:

- memoria conversazioni
- memoria agenti
- memoria progetto
- cronologia

Priorità:

CRITICA

---

## Agent Service

Tipo:

CORE

Missione:

gestire gli agenti AI.

Responsabilità:

- registry
- lifecycle
- capabilities
- assignments
- heartbeat

Oggetti gestiti:

- Agent
- Capability
- Assignment

Priorità:

CRITICA

---

## Node Service

Tipo:

CORE

Missione:

gestire l'infrastruttura distribuita.

Responsabilità:

- node registry
- discovery
- synchronization
- health check
- deployment metadata

Oggetti gestiti:

- Node
- Cluster
- Deployment

Priorità:

CRITICA

---

## Governance Service

Tipo:

CORE

Missione:

garantire identità, affidabilità e audit.

Responsabilità:

- registry authority
- fingerprint authority
- passport authority
- autorizzazioni
- audit

Priorità:

ALTA

---

## API Gateway

Tipo:

CORE

Missione:

esporre i servizi della piattaforma.

Responsabilità:

- REST API
- routing
- versioning
- autenticazione futura

Priorità:

CRITICA

---

# Componenti Esclusi dal Core

## Dashboard

Tipo:

APPLICATION

Motivo:

è un'interfaccia.

Può essere:

- sostituita
- riscritta
- rimossa

senza compromettere il funzionamento del Core.

---

## Command Center

Tipo:

APPLICATION

Motivo:

utilizza il Core ma non ne fa parte.

---

## AI-Learning-Studio

Tipo:

APPLICATION

Motivo:

progetto costruito sopra AI-LAB.

Non è infrastruttura fondamentale.

---

## Inventory Center

Tipo:

APPLICATION

Motivo:

rappresentazione operativa dei dati.

I dati appartengono al Core.

L'interfaccia no.

---

## Deployment Center

Tipo:

APPLICATION

Motivo:

strumento di gestione.

Non servizio fondamentale.

---

## Future Applications

Tipo:

APPLICATION

Esempi:

- Project Manager
- Knowledge Explorer
- Automation Console
- Research Workspace

---

# Componenti di Frontiera

Sono componenti da classificare successivamente.

---

## Event Bus

Stato:

UNDER REVIEW

Possibili classificazioni:

- CORE
- Infrastructure Service

Decisione rimandata.

---

## Workflow Engine

Stato:

UNDER REVIEW

Possibili classificazioni:

- CORE
- Application Service

Decisione rimandata.

---

## Automation Engine

Stato:

UNDER REVIEW

Possibili classificazioni:

- CORE
- Platform Extension

Decisione rimandata.

---

# Regola di Ammissibilità al Core

Un nuovo componente può entrare nel Core solo se soddisfa almeno due condizioni.

Condizioni:

- richiesto da tutti i progetti
- necessario al funzionamento della piattaforma
- produce conoscenza condivisa
- gestisce stato globale
- non può essere implementato come applicazione esterna

---

# Layer Architetturali

## Layer 1

Platform Core

```text
Runtime Service
Knowledge Service
Memory Service
Agent Service
Node Service
Governance Service
API Gateway
```

---

## Layer 2

Platform Extensions

```text
Event Bus
Automation
Workflow Engine
Analytics
```

---

## Layer 3

Applications

```text
AI-Learning-Studio
Command Center
Inventory Center
Deployment Center
Future Apps
```

---

# Ownership Model

## Core Team

Responsabile di:

- Runtime
- Knowledge
- Memory
- Agents
- Nodes
- Governance
- APIs

---

## Application Layer

Responsabile di:

- UX
- Dashboard
- Workspace
- Tool specifici

---

# Architettura Finale

```text
Windows

    │

    ▼

AI-LAB CORE

    ├── Runtime Service
    ├── Knowledge Service
    ├── Memory Service
    ├── Agent Service
    ├── Node Service
    ├── Governance Service
    └── API Gateway

            │

            ▼

PLATFORM EXTENSIONS

    ├── Event Bus
    ├── Workflow Engine
    ├── Automation
    └── Analytics

            │

            ▼

APPLICATIONS

    ├── AI-Learning-Studio
    ├── Command Center
    ├── Deployment Center
    ├── Inventory Center
    └── Future Applications
```

---

# Decisioni Approvate

✅ AI-LAB è la piattaforma principale

✅ La conoscenza è il dominio centrale

✅ Runtime appartiene al Core

✅ Memory appartiene al Core

✅ Knowledge appartiene al Core

✅ Agents appartengono al Core

✅ Nodes appartengono al Core

✅ Governance appartiene al Core

✅ Dashboard NON appartiene al Core

✅ AI-Learning-Studio NON appartiene al Core

✅ Le applicazioni devono dipendere dal Core e non viceversa

---

# Documento Successivo

KNOWLEDGE_REPOSITORY_SPECIFICATION.md

Obiettivo:

definire la struttura fisica e logica della directory:

```text
knowledge/
```

che diventerà il primo componente concreto del futuro Knowledge Service.