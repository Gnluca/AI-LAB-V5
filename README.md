# AI-LAB Studio

Applicazione desktop PyQt6 con chat locale Ollama e persistenza SQLite.

## Avvio su Windows

```powershell
py -m venv .venv
.venv\Scripts\activate
python -m pip install -r requirements.txt
python app.py
```

Assicurati che Ollama sia installato e in esecuzione. Per esempio:

```powershell
ollama pull llama3.2
ollama serve
```

La console rileva i modelli installati tramite `GET /api/tags`. La generazione usa `POST /api/chat` in streaming. L'URL predefinito è `http://localhost:11434`.

## Struttura e persistenza

- Entità `Project`, `Conversation`, `Message`, `Artifact`: dataclass standard.
- SQLite tramite `sqlite3`, senza ORM.
- SQL e migrazione iniziale confinati in `storage/`.
- Repository indipendenti dalla GUI.
- Database creato automaticamente in `data/ai_lab_studio.sqlite3`.
- Al primo avvio vengono creati il progetto `AI-LAB` e una conversazione iniziale.

## Fase 6 - Knowledge Base e anti-allucinazione

La chat risponde solo sulla base dei documenti presenti nella Knowledge Base, che coincide con la tabella `artifacts` del progetto attivo (schema invariato, `storage/001_initial.sql`).

1. Importa i documenti di testo dalla vista **Artifacts** (`Importa documento…`: txt, md, py, json, csv, sql, log, yaml, ini, toml…).
2. Ad ogni domanda `core/rag_service.py` divide i documenti in frammenti e recupera i più pertinenti (BM25 lessicale, senza dipendenze aggiuntive).
3. `core/grounding.py` decide l'esito prima di interpellare il modello:
   - indice vuoto → segnalazione di possibile problema di connessione/indicizzazione, nessuna generazione;
   - nessun frammento pertinente → risposta fissa `Informazione non presente nella base di conoscenza attuale.`, nessuna generazione;
   - frammenti pertinenti → generazione con system prompt vincolato al solo contesto, temperatura 0 e citazione delle fonti.
4. A fine risposta il controllo `finalize_response` riduce a formula fissa ogni risposta che contiene la formula di assenza dati e aggiunge le fonti recuperate se il modello non ne ha citata nessuna.

Parametri in `data/settings.json`: `rag_top_k`, `rag_chunk_size`, `rag_chunk_overlap`, `rag_min_coverage`, `rag_max_context_chars`, `llm_temperature`, `llm_num_ctx`. La chiave storica `ollama_host` è accettata come alias di `ollama_url`.

Limite noto: il retrieval è lessicale; una domanda formulata con sinonimi assenti nei documenti produce la risposta di assenza dati.

## Font

Il warning `QFont::setPointSize: Point size <= 0 (-1)` è associato a font definiti in pixel. Gli stylesheet usano solo unità `pt` e `ui/fonts.py` imposta all'avvio un font applicativo con dimensione in punti valida.

## Test

```powershell
python -m unittest discover -s tests -v
```

I test della Fase 6 non richiedono PyQt6 né Ollama.

## Avvio dalla root

Eseguire `python app.py` dalla directory `AI-LAB-Studio`. Gli import tra moduli locali sono assoluti.
