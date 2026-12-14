# tests/test_database.py
"""Test unitari pytest per DatabaseManager (Source of Truth)."""

from __future__ import annotations

from pathlib import Path

from database.database_manager import DatabaseManager


def test_database_manager_crud(tmp_path: Path) -> None:
    """Verifica creazione tabella, inserimento e lettura tramite DatabaseManager."""
    db_file = tmp_path / "test_studio.sqlite3"
    mgr = DatabaseManager(db_file)
    mgr.execute("CREATE TABLE items (id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL);")
    affected = mgr.execute("INSERT INTO items (name) VALUES (?);", ("node-41",))
    assert affected == 1

    rows = mgr.fetch_all("SELECT id, name FROM items WHERE name = ?;", ("node-41",))
    assert len(rows) == 1
    assert rows[0]["name"] == "node-41"