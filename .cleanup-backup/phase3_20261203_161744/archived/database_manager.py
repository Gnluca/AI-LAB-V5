import logging
import os
import sqlite3
from abc import ABC, abstractmethod
from contextlib import contextmanager
from typing import Any, Callable, Generator, Generic, Iterable, List, Optional, Sequence, Tuple, TypeVar, Union

ParamsType = Union[Sequence[Any], dict[str, Any]]
MigrationStep = Tuple[int, str, Union[str, Callable[["DatabaseManager"], None]]]
T = TypeVar("T")


class DatabaseError(Exception):
    """Eccezione personalizzata per errori legati alle operazioni sul database."""
    pass


class DatabaseManager:
    """
    Gestisce la connessione, l'esecuzione delle query, le transazioni,
    il logging strutturato, le migrazioni dello schema e l'integrazione
    con il pattern Repository.
    """

    def __init__(
        self,
        db_path: str = ":memory:",
        logger: Optional[logging.Logger] = None,
    ) -> None:
        self.db_path: str = db_path
        self._connection: Optional[sqlite3.Connection] = None
        self.logger: logging.Logger = logger or logging.getLogger(
            f"{__name__}.{self.__class__.__name__}"
        )

    @property
    def is_connected(self) -> bool:
        """Restituisce True se la connessione al database è attiva."""
        return self._connection is not None

    def connect(self) -> None:
        """Apre la connessione al database."""
        if self._connection is not None:
            self.logger.debug("Connessione già attiva su '%s'.", self.db_path)
            return
        try:
            self._connection = sqlite3.connect(self.db_path)
            self._connection.row_factory = sqlite3.Row
            self._connection.execute("PRAGMA foreign_keys = ON;")
            self.logger.info("Connessione aperta con successo su '%s'.", self.db_path)
        except sqlite3.Error as exc:
            self.logger.error("Errore durante la connessione a '%s': %s", self.db_path, exc)
            raise DatabaseError(f"Errore durante la connessione al database: {exc}") from exc

    def disconnect(self) -> None:
        """Chiude in sicurezza la connessione al database se attiva."""
        if self._connection is not None:
            try:
                self._connection.close()
                self.logger.info("Connessione chiusa su '%s'.", self.db_path)
            except sqlite3.Error as exc:
                self.logger.error("Errore durante la chiusura della connessione: %s", exc)
                raise DatabaseError(f"Errore durante la chiusura della connessione: {exc}") from exc
            finally:
                self._connection = None

    def _ensure_connected(self) -> sqlite3.Connection:
        """Verifica che la connessione sia aperta e la restituisce."""
        if self._connection is None:
            self.logger.error("Tentativo di esecuzione operazione senza connessione attiva.")
            raise DatabaseError("Operazione non consentita: nessuna connessione attiva al database.")
        return self._connection

    def execute(self, query: str, params: Optional[ParamsType] = None) -> int:
        """
        Esegue una singola query SQL parametrica (INSERT, UPDATE, DELETE, DDL).
        """
        conn = self._ensure_connected()
        self.logger.debug("EXECUTE | Query: %s | Params: %s", " ".join(query.split()), params)
        try:
            cursor = conn.cursor()
            cursor.execute(query, params or ())
            return cursor.rowcount
        except sqlite3.Error as exc:
            self.logger.error("Errore SQL in execute(): %s | Query: %s", exc, query)
            raise DatabaseError(f"Errore nell'esecuzione della query: {exc}") from exc

    def execute_many(self, query: str, params_seq: Iterable[ParamsType]) -> int:
        """
        Esegue una query SQL ripetutamente su una sequenza di parametri.
        """
        conn = self._ensure_connected()
        params_list = list(params_seq)
        self.logger.debug(
            "EXECUTE_MANY | Query: %s | Batch size: %d",
            " ".join(query.split()),
            len(params_list),
        )
        try:
            cursor = conn.cursor()
            cursor.executemany(query, params_list)
            return cursor.rowcount
        except sqlite3.Error as exc:
            self.logger.error("Errore SQL in execute_many(): %s | Query: %s", exc, query)
            raise DatabaseError(f"Errore nell'esecuzione multipla (execute_many): {exc}") from exc

    def fetch_one(self, query: str, params: Optional[ParamsType] = None) -> Optional[sqlite3.Row]:
        """
        Esegue una query di selezione e restituisce un singolo record (o None).
        """
        conn = self._ensure_connected()
        self.logger.debug("FETCH_ONE | Query: %s | Params: %s", " ".join(query.split()), params)
        try:
            cursor = conn.cursor()
            cursor.execute(query, params or ())
            return cursor.fetchone()
        except sqlite3.Error as exc:
            self.logger.error("Errore SQL in fetch_one(): %s | Query: %s", exc, query)
            raise DatabaseError(f"Errore durante fetch_one: {exc}") from exc

    def fetch_all(self, query: str, params: Optional[ParamsType] = None) -> List[sqlite3.Row]:
        """
        Esegue una query di selezione e restituisce tutti i record trovati.
        """
        conn = self._ensure_connected()
        self.logger.debug("FETCH_ALL | Query: %s | Params: %s", " ".join(query.split()), params)
        try:
            cursor = conn.cursor()
            cursor.execute(query, params or ())
            return cursor.fetchall()
        except sqlite3.Error as exc:
            self.logger.error("Errore SQL in fetch_all(): %s | Query: %s", exc, query)
            raise DatabaseError(f"Errore durante fetch_all: {exc}") from exc

    def commit(self) -> None:
        """Conferma in modo permanente le modifiche della transazione corrente."""
        conn = self._ensure_connected()
        try:
            conn.commit()
            self.logger.debug("Transazione confermata (COMMIT).")
        except sqlite3.Error as exc:
            self.logger.error("Errore durante il commit: %s", exc)
            raise DatabaseError(f"Errore durante il commit della transazione: {exc}") from exc

    def rollback(self) -> None:
        """Annulla le modifiche non ancora confermate della transazione corrente."""
        conn = self._ensure_connected()
        try:
            conn.rollback()
            self.logger.warning("Transazione annullata (ROLLBACK).")
        except sqlite3.Error as exc:
            self.logger.error("Errore durante il rollback: %s", exc)
            raise DatabaseError(f"Errore durante il rollback della transazione: {exc}") from exc

    @contextmanager
    def transaction(self) -> Generator["DatabaseManager", None, None]:
        """
        Context manager di utilità per gestire automaticamente commit e rollback.
        Ideale per coordinare più operazioni o più Repository in un'unica unità di lavoro.
        """
        self.logger.debug("Avvio blocco transazionale.")
        try:
            yield self
            self.commit()
        except Exception as exc:
            self.logger.warning("Eccezione nel blocco transazionale (%s): eseguo rollback.", exc)
            self.rollback()
            raise

    # -----------------------------------------------------------------
    # Supporto alle Migrazioni (Schema Versioning)
    # -----------------------------------------------------------------
    def _ensure_migrations_table(self) -> None:
        """Crea la tabella di tracking delle migrazioni se non esiste."""
        self.execute(
            """
            CREATE TABLE IF NOT EXISTS schema_migrations (
                version INTEGER PRIMARY KEY,
                description TEXT NOT NULL,
                applied_at TEXT NOT NULL DEFAULT (datetime('now'))
            )
            """
        )
        self.commit()

    def get_schema_version(self) -> int:
        """Restituisce l'ultima versione di migrazione applicata (0 se nessuna)."""
        self._ensure_migrations_table()
        row = self.fetch_one("SELECT COALESCE(MAX(version), 0) AS current_version FROM schema_migrations")
        return int(row["current_version"]) if row else 0

    def apply_migrations(self, migrations: Sequence[MigrationStep]) -> List[int]:
        """
        Applica in ordine crescente le migrazioni non ancora eseguite.
        Ogni migrazione è una tupla: (versione, descrizione, sql_o_callable).
        Ogni step viene eseguito in transazione atomica.
        """
        self._ensure_migrations_table()
        current_version = self.get_schema_version()
        ordered_migrations = sorted(migrations, key=lambda m: m[0])
        applied_versions: List[int] = []

        for version, description, action in ordered_migrations:
            if version <= current_version:
                self.logger.debug("Migrazione v%d ('%s') già applicata: saltata.", version, description)
                continue

            self.logger.info("Applicazione migrazione v%d: %s...", version, description)
            try:
                if callable(action):
                    action(self)
                else:
                    self._ensure_connected().executescript(action)

                self.execute(
                    "INSERT INTO schema_migrations (version, description) VALUES (?, ?)",
                    (version, description),
                )
                self.commit()
                applied_versions.append(version)
                self.logger.info("Migrazione v%d completata con successo.", version)
            except Exception as exc:
                self.rollback()
                self.logger.error("Migrazione v%d fallita ('%s'): %s", version, description, exc)
                raise DatabaseError(f"Errore nella migrazione v{version} ({description}): {exc}") from exc

        if not applied_versions:
            self.logger.info("Database già aggiornato alla versione v%d.", current_version)
        return applied_versions

    # -----------------------------------------------------------------
    # Helper Repository-Friendly
    # -----------------------------------------------------------------
    def insert_and_get_id(self, query: str, params: Optional[ParamsType] = None) -> int:
        """
        Esegue una INSERT e restituisce l'ID autogenerato (lastrowid),
        utile nei Repository per popolare l'identificativo dell'entità appena creata.
        """
        conn = self._ensure_connected()
        self.logger.debug("INSERT_AND_GET_ID | Query: %s | Params: %s", " ".join(query.split()), params)
        try:
            cursor = conn.cursor()
            cursor.execute(query, params or ())
            if cursor.lastrowid is None:
                raise DatabaseError("Impossibile recuperare lastrowid dopo l'inserimento.")
            return int(cursor.lastrowid)
        except sqlite3.Error as exc:
            self.logger.error("Errore SQL in insert_and_get_id(): %s | Query: %s", exc, query)
            raise DatabaseError(f"Errore durante l'inserimento con recupero ID: {exc}") from exc

    def fetch_model(
        self,
        query: str,
        mapper: Callable[[sqlite3.Row], T],
        params: Optional[ParamsType] = None,
    ) -> Optional[T]:
        """
        Esegue fetch_one e trasforma direttamente la riga in un oggetto/entità
        tramite una funzione mapper.
        """
        row = self.fetch_one(query, params)
        return mapper(row) if row is not None else None

    def fetch_models(
        self,
        query: str,
        mapper: Callable[[sqlite3.Row], T],
        params: Optional[ParamsType] = None,
    ) -> List[T]:
        """
        Esegue fetch_all e trasforma tutte le righe in una lista di oggetti/entità
        tramite una funzione mapper.
        """
        rows = self.fetch_all(query, params)
        return [mapper(row) for row in rows]

    def __enter__(self) -> "DatabaseManager":
        self.connect()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        if exc_type is not None and self.is_connected:
            self.rollback()
        self.disconnect()


# =====================================================================
# Pattern Repository-Friendly: Classe Base e Implementazione Concreta
# =====================================================================
class BaseRepository(ABC, Generic[T]):
    """
    Classe base astratta per Repository.
    Riceve DatabaseManager tramite Dependency Injection e non gestisce
    direttamente il ciclo di vita della connessione, permettendo al chiamante
    (es. Service / Unit of Work) di coordinare le transazioni.
    """

    def __init__(self, db: DatabaseManager) -> None:
        self.db = db

    @abstractmethod
    def _to_entity(self, row: sqlite3.Row) -> T:
        """Converte un record sqlite3.Row nell'entità di dominio."""
        raise NotImplementedError


class Utente:
    """Modello di dominio di esempio."""

    def __init__(self, id: Optional[int], nome: str, email: str, attivo: bool = True) -> None:
        self.id = id
        self.nome = nome
        self.email = email
        self.attivo = attivo

    def __repr__(self) -> str:
        return f"Utente(id={self.id!r}, nome={self.nome!r}, email={self.email!r}, attivo={self.attivo!r})"


class UtenteRepository(BaseRepository[Utente]):
    """Repository concreto per la persistenza dell'entità Utente."""

    def _to_entity(self, row: sqlite3.Row) -> Utente:
        return Utente(
            id=row["id"],
            nome=row["nome"],
            email=row["email"],
            attivo=bool(row["attivo"]),
        )

    def add(self, utente: Utente) -> Utente:
        new_id = self.db.insert_and_get_id(
            "INSERT INTO utenti (nome, email, attivo) VALUES (?, ?, ?)",
            (utente.nome, utente.email, int(utente.attivo)),
        )
        utente.id = new_id
        return utente

    def get_by_id(self, user_id: int) -> Optional[Utente]:
        return self.db.fetch_model(
            "SELECT id, nome, email, attivo FROM utenti WHERE id = ?",
            self._to_entity,
            (user_id,),
        )

    def get_by_email(self, email: str) -> Optional[Utente]:
        return self.db.fetch_model(
            "SELECT id, nome, email, attivo FROM utenti WHERE email = ?",
            self._to_entity,
            (email,),
        )

    def list_all(self) -> List[Utente]:
        return self.db.fetch_models(
            "SELECT id, nome, email, attivo FROM utenti ORDER BY id",
            self._to_entity,
        )

    def update(self, utente: Utente) -> bool:
        if utente.id is None:
            raise ValueError("Impossibile aggiornare un utente senza ID.")
        affected = self.db.execute(
            "UPDATE utenti SET nome = ?, email = ?, attivo = ? WHERE id = ?",
            (utente.nome, utente.email, int(utente.attivo), utente.id),
        )
        return affected > 0

    def delete(self, user_id: int) -> bool:
        affected = self.db.execute("DELETE FROM utenti WHERE id = ?", (user_id,))
        return affected > 0


# =====================================================================
# Esempio pratico completo: Logging + Migrazioni + Repository
# =====================================================================
if __name__ == "__main__":
    # 1. Configurazione Logging
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s | %(levelname)-7s | %(name)s | %(message)s",
        datefmt="%H:%M:%S",
    )

    # 2. Definizione delle migrazioni incrementali dello schema
    MIGRATIONS: List[MigrationStep] = [
        (
            1,
            "Creazione tabella utenti base",
            """
            CREATE TABLE utenti (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                nome TEXT NOT NULL,
                email TEXT UNIQUE NOT NULL
            );
            """,
        ),
        (
            2,
            "Aggiunta colonna attivo su utenti",
            """
            ALTER TABLE utenti ADD COLUMN attivo INTEGER NOT NULL DEFAULT 1;
            """,
        ),
    ]

    # 3. Utilizzo con Context Manager, Migrazioni e Repository
    with DatabaseManager(":memory:") as db:
        # Applica le migrazioni dello schema
        applicate = db.apply_migrations(MIGRATIONS)
        print(f"\nMigrazioni applicate in questa sessione: {applicate}")
        print(f"Versione schema attuale: v{db.get_schema_version()}\n")

        # Istanziazione del Repository tramite Dependency Injection
        repo = UtenteRepository(db)

        # Inserimenti coordinati in una transazione atomica
        with db.transaction():
            u1 = repo.add(Utente(id=None, nome="Giulia Bianchi", email="giulia@example.com"))
            u2 = repo.add(Utente(id=None, nome="Marco Rossi", email="marco@example.com", attivo=False))

        # Test rollback automatico su errore di vincolo UNIQUE
        try:
            with db.transaction():
                repo.add(Utente(id=None, nome="Utente Valido", email="valido@example.com"))
                # Fallisce per email duplicata -> annulla anche "Utente Valido"
                repo.add(Utente(id=None, nome="Duplicato", email="giulia@example.com"))
        except DatabaseError as err:
            print(f"[Transazione annullata correttamente]: {err}\n")

        # Operazioni di lettura e aggiornamento tramite Repository
        trovato = repo.get_by_id(u1.id)  # type: ignore[arg-type]
        print("Utente recuperato per ID:", trovato)

        if trovato:
            trovato.nome = "Giulia Bianchi-Verdi"
            with db.transaction():
                repo.update(trovato)

        print("\nElenco completo utenti nel database:")
        for utente in repo.list_all():
            print(" ->", utente)
