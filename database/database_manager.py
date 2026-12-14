"""Source of Truth per la gestione del database SQLite in AI-LAB-Studio."""

from __future__ import annotations

import logging
import sqlite3
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)


class DatabaseManagerError(RuntimeError):
    """Errore nella gestione connessione o esecuzione query SQLite."""


class DatabaseManager:
    """Gestore centralizzato delle connessioni SQLite (1 Domain = 1 Manager = 1 Source Of Truth)."""

    def __init__(self, db_path: str | Path) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        logger.info("Inizializzato DatabaseManager su percorso: %s", self.db_path)

    def connect(self) -> sqlite3.Connection:
        """Apre una connessione SQLite configurata con foreign keys attive e Row factory."""
        try:
            conn = sqlite3.connect(self.db_path, timeout=30.0)
            conn.row_factory = sqlite3.Row
            conn.execute("PRAGMA foreign_keys = ON;")
            return conn
        except sqlite3.Error as exc:
            logger.error("Impossibile connettersi al database '%s': %s", self.db_path, exc)
            raise DatabaseManagerError(f"Connessione DB fallita: {exc}") from exc

    def apply_schema_script(self, sql_script_path: str | Path) -> None:
        """Esegue uno script SQL di inizializzazione o migrazione."""
        script_file = Path(sql_script_path)
        if not script_file.is_file():
            raise DatabaseManagerError(f"Script SQL non trovato: {script_file}")
        try:
            sql_text = script_file.read_text(encoding="utf-8")
            with self.connect() as conn:
                conn.executescript(sql_text)
                conn.commit()
            logger.info("Schema SQL applicato da: %s", script_file)
        except (OSError, sqlite3.Error) as exc:
            logger.error("Errore applicando lo script SQL '%s': %s", script_file, exc)
            raise DatabaseManagerError(f"Applicazione schema fallita: {exc}") from exc

    def fetch_all(self, query: str, params: tuple[Any, ...] = ()) -> list[dict[str, Any]]:
        """Esegue una query SELECT e restituisce una lista di dizionari."""
        try:
            with self.connect() as conn:
                cursor = conn.execute(query, params)
                rows = cursor.fetchall()
                return [dict(row) for row in rows]
        except sqlite3.Error as exc:
            logger.error("Errore in fetch_all: %s | params=%s", exc, params)
            raise DatabaseManagerError(f"Query SELECT fallita: {exc}") from exc

    def execute(self, query: str, params: tuple[Any, ...] = ()) -> int:
        """Esegue INSERT/UPDATE/DELETE e restituisce il numero di righe interessate."""
        try:
            with self.connect() as conn:
                cursor = conn.execute(query, params)
                conn.commit()
                return cursor.rowcount
        except sqlite3.Error as exc:
            logger.error("Errore in execute: %s | params=%s", exc, params)
            raise DatabaseManagerError(f"Query di scrittura fallita: {exc}") from exc