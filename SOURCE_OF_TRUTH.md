# AI-LAB-Studio - Source of Truth

## Principio

Ogni dominio applicativo possiede un solo modulo responsabile.

Non devono esistere implementazioni concorrenti.

---

# Configurazione

Source Of Truth:

config/settings.py

Responsabilità:

- variabili globali
- path
- feature flags
- configurazioni provider

---

# Database

Source Of Truth:

database/database_manager.py

Responsabilità:

- connessioni
- query
- transazioni

---

# Models

Source Of Truth:

models/

File principali:

models/project.py
models/conversation.py
models/message.py

---

# Services

Source Of Truth:

services/

Componenti:

services/chat_service.py
services/conversation_service.py

Responsabilità:

- business logic
- workflow

---

# Provider AI

Source Of Truth:

providers/

Componenti:

providers/base_provider.py
providers/ollama_provider.py
providers/lmstudio_provider.py
providers/gguf_provider.py

---

# Memory

Source Of Truth:

memory/memory_manager.py

Responsabilità:

- context management
- memory persistence

---

# Agent System

Source Of Truth:

src/agents/

Componenti:

AgentManager
AgentRegistry
TaskRouter

---

# API

Source Of Truth:

api/app.py

Responsabilità:

- inizializzazione FastAPI
- registrazione endpoint

---

# Event System

Source Of Truth:

core/event_bus.py

Responsabilità:

- publish
- subscribe
- dispatch

---

# Logging

Source Of Truth:

core/logger.py

Responsabilità:

- logging centralizzato

---

# Modelli AI

Source Of Truth:

models/model_registry.py

Responsabilità:

- registrazione modelli
- caricamento
- unload

---

# Engine C++

Source Of Truth:

cpp/

Componenti previsti:

gguf_parser.cpp
tensor_stream.cpp
model_registry.cpp
upload_queue.cpp
engine.cpp

Responsabilità:

- parsing GGUF
- inferenza nativa
- streaming tensori

---

# Regola Assoluta

1 dominio
=
1 cartella
=
1 manager
=
1 source of truth

Ogni futura implementazione dovrà rispettare questa regola.