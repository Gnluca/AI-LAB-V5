# Regole GUI

## Regola 1

La UI non accede direttamente al database.

Vietato:

cursor.execute(...)

---

## Regola 2

La UI non richiama Ollama direttamente.

Vietato:

requests.post(...)

---

## Regola 3

La UI comunica esclusivamente con:

AppContext

---

## Regola 4

Le finestre non istanziano repository.

Vietato:

SettingsRepository()

ChatRepository()

---

## Regola 5

La UI non contiene logica di business.

Consentito:

- rendering
- eventi
- navigazione

Non consentito:

- query
- retrieval
- embeddings
- salvataggi diretti
