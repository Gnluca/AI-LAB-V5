# MEMORY_ARCHITECTURE.md — AI-LAB-Studio

## 1. Scopo e Perimetro
Definisce l'architettura del modulo di memoria (`src/memory/`) per agenti, sessioni e flussi RAG/LLM in **AI-LAB-Studio** (Python 3.12+, compatibile Windows).

## 2. Componenti
* **`src/memory/working_memory.py`**: contesto attivo a breve termine con capacità limitata per il turno o la sessione corrente.
* **`src/memory/long_term_memory.py`**: archivio strutturato di informazioni consolidate, tag e metadati temporali.
* **`src/memory/vector_memory.py`**: indice di embedding numerici per ricerca per similarità (cosine similarity).
* **`src/memory/memory_manager.py`**: coordinatore unificato che sincronizza working memory, long-term memory e vector memory.

## 3. Regole Architetturali e Dipendenze
* `src/memory/` non deve importare `api/`, `providers/` o UI.
* Il database costituisce la *source of truth* per i dati persistenti; il layer database non dipende da layer superiori.
* L'uso del filesystem deve impiegare `pathlib.Path` e codifica UTF-8 esplicita su Windows.

## 4. Azioni Consigliate
1. Aggiungere `src/memory/__init__.py` con esportazioni esplicite (`__all__`).
2. Integrare `LongTermMemory` e `VectorMemory` con il layer di persistenza/repository configurato.
3. Aggiungere test dedicati in `tests/` per i quattro moduli di `src/memory/`.