# RAG_ARCHITECTURE.md — AI-LAB-Studio

## 1. Scopo e Perimetro
Definisce l'architettura del sottosistema **Retrieval-Augmented Generation (RAG)** e **Grounding** (`rag/rag_service.py` e `rag/grounding.py`) in **AI-LAB-Studio**.

## 2. Componenti e Test
* **`rag/rag_service.py`**: orchestrazione del recupero contestuale, assemblaggio del prompt/contesto e delega ai servizi/provider.
* **`rag/grounding.py`**: validazione della risposta rispetto alle fonti recuperate e gestione delle citazioni/riferimenti.
* **`tests/test_rag_grounding.py`**: verifica del comportamento di retrieval e grounding.

## 3. Source of Truth e Consolidamento
* Il package canonico è `rag/`; le copie in `core/rag_service.py` e `core/grounding.py` vanno consolidate o ridotte a wrapper/re-export verso `rag.*`.
* Il database resta la *source of truth* per le entità e i dati persistenti del sistema.

## 4. Integrazione e Compatibilità
* Predisporre l'integrazione con `src/memory/` per il recupero semantico/vettoriale e con i provider LLM locali/remoti (`providers/`).
* Garantire compatibilità con Python 3.12+ e Windows (`pathlib.Path`, UTF-8).