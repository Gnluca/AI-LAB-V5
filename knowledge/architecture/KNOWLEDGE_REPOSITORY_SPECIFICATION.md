# KNOWLEDGE_REPOSITORY_SPECIFICATION.md

# AI-LAB Knowledge Repository Specification

Version: 1.0

Status: Foundation

Parent Documents:

- AI-LAB Knowledge Architecture v1
- AI-LAB Core Architecture v1
- CORE_BOUNDARIES.md
- CURRENT_STATE.md

---

# Scopo

Questo documento definisce la struttura ufficiale del Repository della Conoscenza AI-LAB.

Il repository rappresenta la fonte primaria della conoscenza umana e artificiale della piattaforma.

Obiettivi:

- centralizzare la conoscenza
- rendere la conoscenza leggibile
- rendere la conoscenza indicizzabile
- supportare agenti e utenti
- costituire la base del futuro Knowledge Service

---

# Principi Fondamentali

## Human First

La conoscenza deve essere leggibile prima dagli esseri umani e poi dalle macchine.

Formato preferito:

```text
Markdown
YAML
JSON
```

---

## File First

Versione 1:

NO database dedicato.

La conoscenza vive in file.

Motivazioni:

- facile backup
- Git friendly
- facile consultazione
- facile migrazione

---

## Single Source of Truth

Ogni concetto deve avere una sola fonte ufficiale.

Esempio:

```text
Node41

→ knowledge/nodes/node41.md
```

Non devono esistere duplicati.

---

## Knowledge Before Code

La conoscenza viene registrata prima dell'implementazione.

Esempio:

```text
Goal:
AI Core Service

esiste nella conoscenza

prima di esistere nel codice
```

---

# Repository Root

```text
knowledge/
```

---

# Struttura Ufficiale

```text
knowledge/

├── systems/
├── nodes/
├── services/
├── agents/
├── projects/
├── goals/
├── architecture/
├── api/
├── governance/
├── documents/
├── decisions/
├── roadmaps/
├── templates/
└── archive/
```

---

# systems/

Contiene la conoscenza del sistema AI-LAB.

Esempi:

```text
knowledge/systems/

AI-LAB.md
Platform.md
Infrastructure.md
```

---

# nodes/

Contiene la descrizione dei nodi.

Esempi:

```text
knowledge/nodes/

Node41.md
Node56.md
```

Schema minimo:

```yaml
entity_type: Node

name: Node41

role: Primary

status: Online
```

---

# services/

Contiene la documentazione dei servizi.

Esempi:

```text
RuntimeService.md
MemoryService.md
KnowledgeService.md
NodeService.md
GovernanceService.md
```

---

# agents/

Contiene la documentazione degli agenti.

Esempi:

```text
KnowledgeAgent.md
MemoryAgent.md
InventoryAgent.md
LabManager.md
```

Schema minimo:

```yaml
entity_type: Agent

name: KnowledgeAgent

mission: Knowledge Management

status: Active
```

---

# projects/

Contiene i progetti gestiti dalla piattaforma.

Esempi:

```text
AI-Learning-Studio.md
Dashboard.md
DDF.md
```

Schema minimo:

```yaml
entity_type: Project

name: AI-Learning-Studio

status: Active

priority: High
```

---

# goals/

Contiene la visione e gli obiettivi.

Esempi:

```text
AI-Core-Service.md
Knowledge-Graph.md
Distributed-Deployment.md
```

Schema minimo:

```yaml
entity_type: Goal

name: AI Core Service

status: Planned

priority: High
```

---

# architecture/

Contiene l'architettura ufficiale della piattaforma.

Documenti iniziali:

```text
AI-LAB_Knowledge_Architecture_v1.md

AI-LAB_Core_Architecture_v1.md

CORE_BOUNDARIES.md

CURRENT_STATE.md
```

---

# api/

Catalogo API.

Esempi:

```text
status.md

runtime-health.md

memory-audit.md

knowledge-status.md
```

Formato:

```yaml
path: /status

method: GET

owner: Runtime Service
```

---

# governance/

Conoscenza governativa della piattaforma.

Contiene:

```text
Registry Authority
Passport Authority
Fingerprint Authority
Policies
Standards
```

---

# documents/

Documentazione generale.

Esempi:

```text
Installation Guide.md

Developer Guide.md

Operations Manual.md
```

---

# decisions/

Repository delle decisioni architetturali.

Formato:

```text
ADR-0001-Core-Boundaries.md

ADR-0002-Knowledge-Repository.md

ADR-0003-Node-Architecture.md
```

---

# ADR

Architecture Decision Record

Template:

```yaml
decision_id: ADR-0001

title: Core Boundaries

status: Approved

date: 2026-11-11

author: AI-LAB Team
```

---

# roadmaps/

Contiene la pianificazione.

Esempi:

```text
Roadmap-2027.md

Knowledge-Roadmap.md

Core-Roadmap.md
```

---

# templates/

Template utilizzati dal Knowledge Service.

Esempi:

```text
AgentTemplate.md

NodeTemplate.md

GoalTemplate.md

ProjectTemplate.md
```

---

# archive/

Documenti storici.

Esempi:

```text
Legacy-V5.md

Legacy-Dashboard.md

Deprecated-Services.md
```

---

# Metadata Standard

Ogni documento deve iniziare con metadata YAML.

Esempio:

```yaml
---
entity_type: Service

name: Runtime Service

status: Active

owner: AI-LAB

version: 1.0

updated_at: 2026-11-11
---
```

---

# Naming Convention

Documenti:

```text
PascalCase.md
```

Esempi:

```text
Node41.md

KnowledgeService.md

AI-Learning-Studio.md
```

---

# Knowledge Registry

Versione 1:

Generato automaticamente da scansione repository.

File:

```text
knowledge_registry.json
```

Contiene:

```json
{
  "systems": [],
  "nodes": [],
  "services": [],
  "agents": [],
  "projects": [],
  "goals": []
}
```

---

# Search Model V1

Ricerca basata su:

- titolo
- metadata
- contenuto

Supporto:

```text
Keyword Search

Tag Search

Entity Search
```

---

# Future