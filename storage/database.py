import sqlite3
from contextlib import closing
from pathlib import Path
from threading import RLock

class DatabaseManager:
    def __init__(self, database_path):
        self.path = Path(database_path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._lock = RLock()

    def connect(self):
        connection = sqlite3.connect(str(self.path), timeout=15)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 15000")
        return connection

    def initialize(self):
        migration = Path(__file__).with_name("001_initial.sql")
        sql = migration.read_text(encoding="utf-8")
        with self._lock, closing(self.connect()) as connection:
            connection.executescript(sql)

    def execute(self, sql, parameters=()):
        # closing() chiude la connessione; "with connection" esegue commit/rollback della transazione.
        with self._lock, closing(self.connect()) as connection:
            with connection:
                cursor = connection.execute(sql, parameters)
                return cursor.lastrowid

    def fetch_one(self, sql, parameters=()):
        with self._lock, closing(self.connect()) as connection:
            row = connection.execute(sql, parameters).fetchone()
            return dict(row) if row else None

    def fetch_all(self, sql, parameters=()):
        with self._lock, closing(self.connect()) as connection:
            return [dict(row) for row in connection.execute(sql, parameters).fetchall()]

    def close(self):
        return None
