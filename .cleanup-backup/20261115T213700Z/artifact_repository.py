"""SQLite repository for artifact metadata."""

from __future__ import annotations

from models import Artifact

from ..serialization import datetime_from_db, datetime_to_db
from .base import Repository


class ArtifactRepository(Repository):
    def create(self, artifact: Artifact) -> Artifact:
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO artifacts(id, project_id, conversation_id, name, artifact_type, path, mime_type, size_bytes, created_at, updated_at) "
                "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                (artifact.id, artifact.project_id, artifact.conversation_id, artifact.name, artifact.artifact_type, artifact.path,
                 artifact.mime_type, artifact.size_bytes, datetime_to_db(artifact.created_at), datetime_to_db(artifact.updated_at)),
            )
        return artifact

    def get(self, artifact_id: str) -> Artifact | None:
        row = self.database.connection.execute("SELECT * FROM artifacts WHERE id = ?", (artifact_id,)).fetchone()
        return self._from_row(row) if row else None

    def list_by_project(self, project_id: str) -> list[Artifact]:
        rows = self.database.connection.execute(
            "SELECT * FROM artifacts WHERE project_id = ? ORDER BY updated_at DESC",
            (project_id,),
        ).fetchall()
        return [self._from_row(row) for row in rows]

    def update(self, artifact: Artifact) -> Artifact:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE artifacts SET conversation_id = ?, name = ?, artifact_type = ?, path = ?, mime_type = ?, size_bytes = ?, updated_at = ? WHERE id = ?",
                (artifact.conversation_id, artifact.name, artifact.artifact_type, artifact.path, artifact.mime_type, artifact.size_bytes,
                 datetime_to_db(artifact.updated_at), artifact.id),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Artifact not found: {artifact.id}")
        return artifact

    def delete(self, artifact_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute("DELETE FROM artifacts WHERE id = ?", (artifact_id,))
            return cursor.rowcount > 0

    @staticmethod
    def _from_row(row: object) -> Artifact:
        return Artifact(
            id=row["id"], project_id=row["project_id"], conversation_id=row["conversation_id"], name=row["name"],
            artifact_type=row["artifact_type"], path=row["path"], mime_type=row["mime_type"], size_bytes=row["size_bytes"],
            created_at=datetime_from_db(row["created_at"]), updated_at=datetime_from_db(row["updated_at"]),
        )
