"""SQLite repository for conversations."""

from __future__ import annotations

from models import Conversation

from ..serialization import datetime_from_db, datetime_to_db
from .base import Repository


class ConversationRepository(Repository):
    def create(self, conversation: Conversation) -> Conversation:
        with self.database.transaction() as connection:
            connection.execute(
                "INSERT INTO conversations(id, project_id, title, created_at, updated_at) VALUES (?, ?, ?, ?, ?)",
                (conversation.id, conversation.project_id, conversation.title, datetime_to_db(conversation.created_at), datetime_to_db(conversation.updated_at)),
            )
        return conversation

    def get(self, conversation_id: str) -> Conversation | None:
        row = self.database.connection.execute("SELECT * FROM conversations WHERE id = ?", (conversation_id,)).fetchone()
        return self._from_row(row) if row else None

    def list_by_project(self, project_id: str) -> list[Conversation]:
        rows = self.database.connection.execute(
            "SELECT * FROM conversations WHERE project_id = ? ORDER BY updated_at DESC",
            (project_id,),
        ).fetchall()
        return [self._from_row(row) for row in rows]

    def update(self, conversation: Conversation) -> Conversation:
        with self.database.transaction() as connection:
            cursor = connection.execute(
                "UPDATE conversations SET title = ?, updated_at = ? WHERE id = ?",
                (conversation.title, datetime_to_db(conversation.updated_at), conversation.id),
            )
            if cursor.rowcount == 0:
                raise ValueError(f"Conversation not found: {conversation.id}")
        return conversation

    def delete(self, conversation_id: str) -> bool:
        with self.database.transaction() as connection:
            cursor = connection.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))
            return cursor.rowcount > 0

    @staticmethod
    def _from_row(row: object) -> Conversation:
        return Conversation(
            id=row["id"], project_id=row["project_id"], title=row["title"],
            created_at=datetime_from_db(row["created_at"]), updated_at=datetime_from_db(row["updated_at"]),
        )
