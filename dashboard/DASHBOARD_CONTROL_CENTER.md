# AI-LAB Control Center

Avvio: `START_AI_LAB.bat`, poi aprire `http://127.0.0.1:8000/dashboard/`.

- La dashboard legge lo schema `/openapi.json` e costruisce l'API Explorer con tutti gli endpoint registrati da FastAPI.
- GET sono eseguite come letture; POST/PUT/PATCH/DELETE e GET con nomi operativi sensibili richiedono conferma.
- La chat usa `POST /chat`, che inoltra il messaggio al server Ollama configurato (`OLLAMA_URL`, `OLLAMA_MODEL`) e salva prompt/risposta nella memoria JSON.
- Swagger rimane disponibile su `/docs`.

Nota: la dashboard abilita l'accesso alle operazioni già esposte dal backend; non inventa controlli per servizi che non hanno endpoint. Le risposte delle API rappresentano lo stato dichiarato dal backend e vanno verificate sui servizi reali.
