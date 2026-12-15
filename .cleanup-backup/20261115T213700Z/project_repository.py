"""SQLite repository for projects."""

from __future__ import annotations

from datetime import datetime

from models import Project

from ..serialization import datetime_from_db, datetime_to_db
from .base import Repository


class ProjectRepository(Repository):
    def create(self, project: Project) -> Project:
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO projects(id, name, description, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (project.id, project.name, project.description, datetime_to_db(project.created_at), datetime_to_db(project.updated_at)),
            )
        return project

    def get(self, project_id: str) -> Project | None:
        row = self.database.connection.execute("SELECT * FROM projects WHERE id = ?", (project_id,)).fetchone()
        return self._from_row(row) if row else None

    def get_by_name(self, name: str) -> Project | None:
        row = self.database.connection.execute("SELECT * FROM projects WHERE name = ?", (name,)).fetchone()
        return self._from_row(row) if row else None

    def list(self) -> list[Project]:
        rows = self.database.connection.execute("SELECT * FROM projects ORDER BY name COLLATE NOCASE").fetchall()
        return [self._from_row(row) for row in rows]

    def update(self, project: Project) -> Project:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE projects SET name = ?, description = ?, updated_at = ? WHERE id = ?",
                (project.name, project.description, datetime_to_db(project.updated_at), project.id),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Project not found: {project.id}")
        return project

    def delete(self, project_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute("DELETE FROM projects WHERE id = ?", (project_id,))
            return cursor.rowcount > 0

    def get_or_create_default(self, name: str = "AI-LAB") -> Project:
        existing = self.get_by_name(name)
        if existing:
            return existing
        try:
            return self.create(Project(name=name))
        except Exception:
            # Handles a concurrent creator without masking other callers' errors.
            existing = self.get_by_name(name)
            if existing:
                return existing
            raise

    @staticmethod
    def _from_row(row: object) -> Project:
        return Project(
            id=row["id"], name=row["name"], description=row["description"],
            created_at=datetime_from_db(row["created_at"]), updated_at=datetime_from_db(row["updated_at"]),
        )
